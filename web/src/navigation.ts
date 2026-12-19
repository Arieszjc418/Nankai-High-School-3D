import { Box3, BufferAttribute, BufferGeometry, Ray, Triangle, Vector3 } from 'three';
import { Capsule } from 'three/addons/math/Capsule.js';
import { Octree } from 'three/addons/math/Octree.js';
import type { CampusManifest } from './schema.d.ts';
import type { WalkGeometry } from './walk-geometry.ts';

type Route = CampusManifest['routes'][number];
type Surface = CampusManifest['navigation']['surfaces'][number];

const RADIUS = 0.25, EYE = 1.68, STEP = 0.22;
export const RUN_SPEED = 12.8;
// Keep collision sampling independent of the player's pace, even at low FPS.
const MAX_STRIDE = .15;
const EPS = 1e-6, SEAM = 1e-5, CONTACT = 0.002;
const NO_GROUND = '缺少连续可步行地面，或高差超过 22 厘米';
const BLOCKED = '有障碍物或通行净空不足';

// Only closed collision components have an interior. An open fence must not
// turn the entire half-space behind it into a solid.
function closed(indices: number[], vertices: number): boolean {
  const edges = new Set<number>();
  for (let i = 0; i < indices.length; i++) {
    const a = indices[i], b = indices[i % 3 === 2 ? i - 2 : i + 1];
    const key = Math.min(a, b) * vertices + Math.max(a, b);
    if (!edges.delete(key)) edges.add(key);
  }
  return edges.size === 0;
}

function interpolate(route: Route, i: number, t: number, out: Vector3): Vector3 {
  const a = route.points[i - 1], b = route.points[i];
  return out.set(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2]));
}

export class Navigation {
  private readonly views: CampusManifest['views'];
  private readonly ground = new Octree();
  private readonly walls = new Octree();
  private readonly floors = new Map<Triangle, string>();
  private readonly solids = new Set<Triangle>();
  private readonly distances = new WeakMap<Route, Float64Array>();

  private readonly candidates: Triangle[] = [];
  private readonly bounds = new Box3();
  private readonly down = new Ray(new Vector3(), new Vector3(0, -1, 0));
  private readonly probe = new Ray(new Vector3(), new Vector3(0.371, 1, 0.613).normalize());
  private readonly hit = new Vector3();
  private readonly body = new Capsule(new Vector3(), new Vector3(), RADIUS);
  private readonly reverse = new Triangle();
  private readonly projected = new Triangle();
  private readonly startWeights = new Vector3();
  private readonly endWeights = new Vector3();
  private readonly normal = new Vector3();
  private readonly next = new Vector3();
  private readonly previous = new Vector3();

  constructor(manifest: CampusManifest) {
    this.views = manifest.views;
    for (const surface of manifest.navigation.surfaces) this.add(surface);
    for (const tree of [this.ground, this.walls]) {
      // Bound subdivision of overlapping, campus-sized planar triangles.
      tree.maxLevel = 5;
      tree.trianglesPerLeaf = 16;
      if (tree.triangles.length) {
        // Octree pads only the lower corner. Rounding the child bounds inward
        // on the opposite side can drop an entire coplanar outer face.
        tree.bounds.max.addScalar(EPS);
        tree.build();
      }
    }
  }

  private add(surface: Surface): void {
    const { positions, indices, role, asset_id, component_id } = surface;
    const count = positions.length / 3;
    if (!Number.isInteger(count) || indices.length % 3 || indices.some(i => i < 0 || i >= count)) {
      throw new Error(`导航三角网无效：${asset_id}/${component_id}`);
    }
    // CPU-only, per-component indexed geometry. No render mesh or scene node.
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(new Float64Array(positions), 3));
    geometry.setIndex(indices);
    const position = geometry.getAttribute('position');
    const index = geometry.getIndex()!;
    const vertices = Array.from({ length: count }, (_, i) => new Vector3().fromBufferAttribute(position, i));
    const solid = role === 'collision' && closed(indices, count);
    for (let i = 0; i < index.count; i += 3) {
      const triangle = new Triangle(vertices[index.getX(i)], vertices[index.getX(i + 1)], vertices[index.getX(i + 2)]);
      if (!triangle.getArea()) continue;
      if (role === 'walkable' && Math.abs(triangle.getNormal(this.normal).y) > EPS) {
        this.floors.set(triangle, asset_id);
        this.ground.addTriangle(triangle);
      } else {
        this.walls.addTriangle(triangle);
        if (solid) this.solids.add(triangle);
      }
    }
    geometry.dispose();
  }

  // Clip the horizontal stride to each supporting triangle in barycentric
  // coordinates. Their union must cover the full stride, even a gap shorter
  // than one frame must stop the walker. Ignore decks at other elevations.
  private continuous(from: Vector3, to: Vector3): boolean {
    let reached = 0;
    // Independently transformed float32 edges at 140 m can differ by several
    // micrometres. Bound this in metres, not a speed-dependent fraction of a frame.
    const stride = Math.hypot(to.x - from.x, to.z - from.z);
    const flat = this.projected, a = this.startWeights, b = this.endWeights;
    do {
      const before = reached;
      for (const tri of this.candidates) {
        flat.set(tri.a, tri.b, tri.c);
        flat.a.y = flat.b.y = flat.c.y = 0;
        if (!flat.getBarycoord(from, a) || !flat.getBarycoord(to, b)) continue;
        let lo = 0, hi = 1;
        for (let i = 0; i < 3; i++) {
          const x = a.getComponent(i), y = b.getComponent(i);
          if (x < 0 && y < 0) { hi = -1; break; }
          if (x < 0) lo = Math.max(lo, x / (x - y));
          if (y < 0) hi = Math.min(hi, x / (x - y));
        }
        if ((lo - reached) * stride > SEAM || hi <= reached) continue;
        const y0 = a.x * tri.a.y + a.y * tri.b.y + a.z * tri.c.y;
        const y1 = b.x * tri.a.y + b.y * tri.b.y + b.z * tri.c.y;
        if (Math.abs(y0 + (y1 - y0) * reached - from.y) > STEP + EPS ||
            Math.abs(y0 + (y1 - y0) * hi - from.y) > STEP + EPS) continue;
        reached = hi;
        if (reached >= 1 - EPS) return true;
      }
      if (reached === before) return false;
    } while (true);
  }

  // Start the ray just above the highest reachable step, not above the scene:
  // a bridge can be a ceiling on one walk and the floor on another.
  private floorAt(point: Vector3, from: Vector3): number | null {
    const high = from.y + STEP + EPS, low = from.y - STEP - EPS;
    this.bounds.min.set(Math.min(point.x, from.x), low, Math.min(point.z, from.z));
    this.bounds.max.set(Math.max(point.x, from.x), high, Math.max(point.z, from.z));
    this.candidates.length = 0;
    this.ground.getBoxTriangles(this.bounds, this.candidates);
    this.down.origin.set(point.x, high, point.z);
    let floor = -Infinity;
    for (const { a, b, c } of this.candidates) {
      if (this.down.intersectTriangle(a, b, c, false, this.hit)) floor = Math.max(floor, this.hit.y);
    }
    if (floor < low || (point !== from && !this.continuous(from, point))) return null;
    return floor;
  }

  private insideSolid(foot: Vector3): boolean {
    if (!this.solids.size) return false;
    this.probe.origin.set(foot.x, foot.y + EYE / 2, foot.z);
    this.candidates.length = 0;
    this.walls.getRayTriangles(this.probe, this.candidates);
    let winding = 0;
    for (const tri of this.candidates) {
      if (this.solids.has(tri) && this.probe.intersectTriangle(tri.a, tri.b, tri.c, false, this.hit)) {
        winding += tri.isFrontFacing(this.probe.direction) ? 1 : -1;
      }
    }
    return winding !== 0;
  }

  private obstructed(x: number, y: number, z: number, from?: Vector3, visibleOnly = false): boolean {
    // Step clearance below the rounded base; the top sphere encloses the eye.
    this.body.start.set(x, y + RADIUS + STEP, z);
    this.body.end.set(x, y + EYE, z);
    if (!visibleOnly) {
      this.candidates.length = 0;
      this.walls.getCapsuleTriangles(this.body, this.candidates);
      this.ground.getCapsuleTriangles(this.body, this.candidates);
    }
    for (const tri of this.candidates) {
      if (Math.max(tri.a.y, tri.b.y, tri.c.y) <= y + STEP + EPS) continue;
      // Octree's triangle test is one-sided; proxies can be single sheets.
      const hit = this.walls.triangleCapsuleIntersect(this.body, tri) ||
        this.walls.triangleCapsuleIntersect(this.body, this.reverse.set(tri.c, tri.b, tri.a));
      if (hit && hit.depth > EPS) {
        this.normal.set(hit.normal.x, 0, hit.normal.z).normalize();
        // A tour takeover or moving leaf may already touch the capsule.
        // Allow escaping contact and moving parallel to it.
        if (from && (x - from.x) * this.normal.x + (z - from.z) * this.normal.z >= -EPS) continue;
        return true;
      }
    }
    return false;
  }

  supported(foot: Vector3): boolean {
    const floor = this.floorAt(foot, foot);
    return floor !== null && Math.abs(floor - foot.y) <= CONTACT &&
      !this.obstructed(foot.x, floor, foot.z) && !this.insideSolid(foot);
  }

  // Start a street-level view where its photographer stood, not at the
  // distant subject of the shot. Keep the route-based fallback for overviews.
  fromEye(eye: Vector3, world: WalkGeometry): Vector3 | null {
    const foot = eye.clone();
    foot.y -= EYE + .46;
    this.candidates.length = 0;
    world.nearby(foot, RADIUS, EYE + RADIUS + .92, this.candidates);
    this.down.origin.set(eye.x, foot.y + .92, eye.z);
    let floor = -Infinity;
    for (const tri of this.candidates) {
      if (this.down.intersectTriangle(tri.a, tri.b, tri.c, false, this.hit) &&
          Math.abs(tri.getNormal(this.normal).y) > .7) floor = Math.max(floor, this.hit.y);
    }
    if (floor < foot.y || this.obstructed(foot.x, floor, foot.z, undefined, true)) return null;
    return foot.setY(floor);
  }

  spawn(viewId: string): Vector3 | null {
    const view = this.views.find(view => view.id === viewId);
    if (!view || !this.floors.size) return null;
    const target = new Vector3().fromArray(view.target);
    const center = new Vector3(), point = new Vector3();
    let best: Vector3 | null = null, distance = Infinity;
    for (const asset of view.asset_id ? [view.asset_id, null] : [null]) {
      for (const [triangle, id] of this.floors) {
        if (asset && id !== asset) continue;
        triangle.closestPointToPoint(target, point);
        if (point.distanceToSquared(target) >= distance) continue;
        triangle.getMidpoint(center);
        // The target and the centroid can both be inside a building. Probe
        // the interior near each corner as well, never inventing a ground Y.
        for (let i = 0; i < 6; i++) {
          if (i === 1) point.lerp(center, Math.min(1, 2 * RADIUS / point.distanceTo(center)));
          if (i === 2) point.copy(center);
          if (i >= 3) point.lerpVectors(center, i === 3 ? triangle.a : i === 4 ? triangle.b : triangle.c, 0.8);
          const d = point.distanceToSquared(target);
          if (d < distance && this.supported(point)) {
            distance = d;
            (best ??= new Vector3()).copy(point);
            if (i === 0) break;
          }
        }
      }
      if (best) break;
    }
    return best;
  }

  private advance(from: Vector3, to: Vector3, world?: WalkGeometry): string | null {
    if (world) {
      // Free walking uses the annotated floors for elevation, never as a
      // perimeter. Only descend to floors below the reachable step; the deck
      // overhead cannot teleport someone walking underneath onto the bridge.
      this.down.origin.set(to.x, from.y + STEP + EPS, to.z);
      this.candidates.length = 0;
      this.ground.getRayTriangles(this.down, this.candidates);
      let floor = 0;
      for (const { a, b, c } of this.candidates) {
        if (this.down.intersectTriangle(a, b, c, false, this.hit)) floor = Math.max(floor, this.hit.y);
      }
      to.y = floor;
      this.candidates.length = 0;
      world.nearby(to, RADIUS, EYE + RADIUS + STEP, this.candidates);
      for (const tri of this.candidates) {
        if (this.down.intersectTriangle(tri.a, tri.b, tri.c, false, this.hit) && this.hit.y > to.y &&
            Math.abs(tri.getNormal(this.normal).y) > .7) to.y = this.hit.y;
      }
      return this.obstructed(to.x, to.y, to.z, from, true) ? BLOCKED : null;
    }
    const y = this.floorAt(to, from);
    if (y === null) return NO_GROUND;
    to.y = y;
    return this.obstructed(to.x, y, to.z) ? BLOCKED : null;
  }

  // Route validation keeps strict support and proxy checks; interactive
  // walking supplies the rendered world to this same stride/slide solver.
  move(foot: Vector3, velocity: Vector3, dt: number, world?: WalkGeometry): void {
    const speed = Math.hypot(velocity.x, velocity.z);
    if (dt <= 0 || !speed || (!world && !this.supported(foot))) return;
    const distance = Math.min(speed, RUN_SPEED) * Math.min(dt, .1);
    const steps = Math.ceil(distance / MAX_STRIDE);
    const scale = distance / (speed * steps);
    const dx = velocity.x * scale, dz = velocity.z * scale;
    for (let i = 0; i < steps; i++) {
      this.next.set(foot.x + dx, foot.y, foot.z + dz);
      const reason = this.advance(foot, this.next, world);
      if (reason === BLOCKED) {
        // Preserve the tangential part of a diagonal walk along a wall.
        const projection = dx * this.normal.x + dz * this.normal.z;
        if (Math.abs(projection) < EPS) break;
        this.next.addScaledVector(this.normal, -projection);
        this.next.y = foot.y;
        if (this.advance(foot, this.next, world)) break;
      } else if (reason) break;
      foot.copy(this.next);
    }
  }

  private lengths(route: Route): Float64Array {
    const cached = this.distances.get(route);
    if (cached) return cached;
    const lengths = new Float64Array(route.points.length);
    for (let i = 1; i < lengths.length; i++) {
      const a = route.points[i - 1], b = route.points[i];
      lengths[i] = lengths[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
    }
    this.distances.set(route, lengths);
    return lengths;
  }

  testRoute(route: Route): string | null {
    if (route.reason !== null) return route.reason || '路线尚未开放';
    const lengths = this.lengths(route);
    if (!lengths.at(-1)) return '缺少有效路线点';
    this.previous.fromArray(route.points[0]);
    if (!this.supported(this.previous)) return '起点没有可安全站立的地面或净空不足';
    for (let i = 1; i < lengths.length; i++) {
      const length = lengths[i] - lengths[i - 1];
      const count = Math.ceil(length / MAX_STRIDE);
      for (let j = 1; j <= count; j++) {
        interpolate(route, i, j / count, this.next);
        const expected = this.next.y;
        const reason = this.advance(this.previous, this.next);
        if (reason) return `第 ${i} 段：${reason}`;
        // Vertices are foot-level observations. Only intermediate samples
        // may snap over a legal step instead of interpolating through air.
        if (Math.abs(this.next.y - expected) > (j === count ? CONTACT : STEP + EPS)) {
          return `第 ${i} 段：路线标高与可步行地面不符`;
        }
        this.previous.copy(this.next);
      }
    }
    return null;
  }

  sample(route: Route, progress: number, out: Vector3): Vector3 {
    const lengths = this.lengths(route);
    if (!lengths.length) throw new RangeError('路线没有采样点');
    const distance = Math.min(1, Math.max(0, progress)) * lengths[lengths.length - 1];
    if (!distance) return out.fromArray(route.points[0]);
    let lo = 0, hi = lengths.length - 1;
    while (hi - lo > 1) {
      const mid = (hi + lo) >>> 1;
      if (lengths[mid] < distance) lo = mid;
      else hi = mid;
    }
    interpolate(route, hi, (distance - lengths[lo]) / (lengths[hi] - lengths[lo]), out);
    const floor = this.floorAt(out, out);
    if (floor !== null && Math.abs(out.y - floor) > EPS) out.y = floor;
    return out;
  }

  dispose(): void {
    this.ground.clear();
    this.walls.clear();
    this.floors.clear();
    this.solids.clear();
    this.candidates.length = 0;
  }
}
