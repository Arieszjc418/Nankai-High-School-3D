import { Box3, BufferGeometry, Float32BufferAttribute, MathUtils, Matrix4, Mesh, Vector3 } from 'three';
import type { Surface } from './schema.d.ts';
import type { Mode } from './state.ts';

const SWING = 1.49;
const OPEN = 6.25, CLOSE = 8;

type Leaf = { motion: Matrix4 } & (
  | { travel: Vector3; track: Vector3 }
  | { pivot: Vector3; angle: number; folded: boolean; parent?: Leaf }
);

// A closed GLB can have continuous rails (even a single triangle) spanning
// several leaves. Cut only the walking copies at the seams, interpolating the
// actual UVs, normals and tangents. Keep the photographic model untouched.
function slice(mesh: Mesh, axis: Vector3, lo: number, hi: number): BufferGeometry | null {
  const { geometry, matrixWorld } = mesh;
  const { index, attributes } = geometry;
  const projected = new Float64Array(attributes.position.count);
  const point = new Vector3();
  let min = Infinity, max = -Infinity;
  for (let i = 0; i < projected.length; i++) {
    const x = point.fromBufferAttribute(attributes.position, i).applyMatrix4(matrixWorld).dot(axis);
    projected[i] = x;
    min = Math.min(min, x);
    max = Math.max(max, x);
  }
  if (max <= lo || min >= hi) return null;
  if (min >= lo && max <= hi) return geometry;

  const streams = Object.entries(attributes).map(([name, src]) => ({ name, src, data: [] as number[] }));
  const indices: number[] = [];
  const existing = new Map<number, number>();
  function vertex(i: number, j = i, t = 0) {
    if (i === j && existing.has(i)) return existing.get(i)!;
    const id = streams[0].data.length / streams[0].src.itemSize;
    for (const { src, data } of streams) {
      for (let k = 0; k < src.itemSize; k++) {
        const a = src.getComponent(i, k);
        data.push(i === j ? a : MathUtils.lerp(a, src.getComponent(j, k), t));
      }
    }
    if (i === j) existing.set(i, id);
    return id;
  }
  const polygon: number[] = [];
  for (let i = 0; i < (index?.count ?? projected.length); i += 3) {
    polygon.length = 0;
    for (let k = 0; k < 3; k++) {
      const j = i + (k + 1) % 3;
      const a = index ? index.getX(i + k) : i + k, b = index ? index.getX(j) : j;
      const x = projected[a], y = projected[b];
      if (x >= lo && x <= hi) polygon.push(vertex(a));
      const first = x < y ? lo : hi, last = x < y ? hi : lo;
      if ((x - first) * (y - first) < 0) polygon.push(vertex(a, b, (first - x) / (y - x)));
      if ((x - last) * (y - last) < 0) polygon.push(vertex(a, b, (last - x) / (y - x)));
    }
    for (let k = 2; k < polygon.length; k++) indices.push(polygon[0], polygon[k - 1], polygon[k]);
  }
  if (!indices.length) return null;
  const result = new BufferGeometry().setIndex(indices);
  for (const { name, src, data } of streams) result.setAttribute(name, new Float32BufferAttribute(data, src.itemSize));
  return result;
}

// Wheel clusters on the 36号 curved gate locate the pivots of the two outer
// wickets and four central folding panels independently of the stone columns.
function wheelCenters(feet: Mesh): Vector3[] {
  const position = feet.geometry.attributes.position;
  const boxes: Box3[] = [];
  const p = new Vector3();
  for (let i = 0; i < position.count; i++) {
    p.fromBufferAttribute(position, i).applyMatrix4(feet.matrixWorld);
    let box = boxes.find(b => b.distanceToPoint(p) < .25);
    if (!box) boxes.push(box = new Box3());
    box.expandByPoint(p);
  }
  return boxes.map(box => box.getCenter(new Vector3()).setY(0)).sort((a, b) => b.z - a.z);
}

class Gate {
  readonly leaves: Leaf[] = [];
  readonly center: Vector3;
  readonly axis: Vector3;
  readonly half: number;
  readonly id: string;
  readonly parts: { mesh: Mesh; source: Mesh; leaf: Leaf; inverseParent: Matrix4 }[] = [];
  changed = false;
  private opening = false;
  private progress = 0;
  private readonly clearance: number;
  private slideEnd = 0;
  approachOffset = 0;

  constructor(id: string, a: Vector3, b: Vector3, clearance: number) {
    this.id = id;
    this.center = a.clone().lerp(b, .5);
    this.axis = b.clone().sub(a).normalize();
    this.half = a.distanceTo(b) / 2;
    this.clearance = clearance;
  }

  leaf(pivot: Vector3, angle: number, folded = false, parent?: Leaf) {
    const leaf = { pivot, angle, folded, parent, motion: new Matrix4() };
    this.leaves.push(leaf);
    return leaf;
  }

  slider(distance: number, track: Vector3) {
    // The adjacent wicket can swing only after the sash clears its jamb.
    // On closing, reverse that sequence before running back along the rail.
    this.slideEnd = .76;
    const leaf = { track, travel: this.axis.clone().multiplyScalar(distance), motion: new Matrix4() };
    this.leaves.push(leaf);
    return leaf;
  }

  bind(mesh: Mesh, leaves: Leaf[], seams: Vector3[] = []) {
    const inverseParent = mesh.parent!.matrixWorld.clone().invert();
    for (let i = 0; i < leaves.length; i++) {
      const geometry = !seams.length ? mesh.geometry : slice(mesh, this.axis,
        i ? seams[i - 1].dot(this.axis) : -Infinity, i < seams.length ? seams[i].dot(this.axis) : Infinity);
      if (!geometry) continue;
      const part = new Mesh(geometry, mesh.material);
      part.name = mesh.name;
      part.userData = mesh.userData;
      part.castShadow = mesh.castShadow;
      part.receiveShadow = mesh.receiveShadow;
      part.visible = part.matrixAutoUpdate = false;
      mesh.parent!.add(part);
      this.parts.push({ mesh: part, source: mesh, leaf: leaves[i], inverseParent });
    }
  }

  approach(point: Vector3, direction: Vector3) {
    direction.set(this.axis.z, 0, -this.axis.x);
    point.copy(this.center).addScaledVector(direction, -7.2);
    point.addScaledVector(this.axis, this.approachOffset);
  }

  update(mode: Mode, foot: Vector3, dt: number, changed: boolean) {
    const active = mode === 'walk' || mode === 'tour';
    const previous = this.progress;
    if (mode === 'orbit') {
      this.progress = 0;
      this.opening = false;
    } else if (active) {
      const dx = foot.x - this.center.x, dz = foot.z - this.center.z;
      const excess = Math.max(0, Math.abs(dx * this.axis.x + dz * this.axis.z) - this.half);
      const distance = Math.hypot(excess, dx * this.axis.z - dz * this.axis.x);
      // Start the long north slide earlier. A sprint must not fast-forward
      // it: walkers meet the moving grille until the centre actually clears.
      const trigger = this.slideEnd ? 11 : OPEN;
      this.opening = Math.abs(foot.y - this.center.y) < 2 && distance < trigger + (this.opening ? CLOSE - OPEN : 0);
      const minimum = this.opening && (!this.slideEnd || mode === 'tour')
        ? MathUtils.clamp((OPEN - distance) / (OPEN - this.clearance), 0, 1) : 0;
      const step = Math.min(.14, dt) * (this.slideEnd ? .36 : 1.4);
      this.progress = MathUtils.clamp(this.progress + (this.opening ? step : -step), minimum, 1);
    }
    this.changed = changed || previous !== this.progress;
    if (this.changed) {
      const t = MathUtils.smoothstep(this.progress, this.slideEnd, 1);
      for (const leaf of this.leaves) {
        if ('travel' in leaf) {
          const slide = MathUtils.smoothstep(this.progress, 0, this.slideEnd);
          const { x, y, z } = leaf.travel;
          leaf.motion.makeTranslation(leaf.track.x + x * slide, y * slide, leaf.track.z + z * slide);
          continue;
        }
        const { pivot, angle, motion, folded, parent } = leaf;
        motion.makeRotationY(angle * (folded ? 1 - t : t));
        motion.setPosition(pivot.x - motion.elements[0] * pivot.x - motion.elements[8] * pivot.z, 0,
          pivot.z - motion.elements[2] * pivot.x - motion.elements[10] * pivot.z);
        if (parent) motion.premultiply(parent.motion);
      }
      for (const { mesh, source, leaf, inverseParent } of this.parts) {
        source.visible = !active;
        mesh.visible = active;
        if (active) {
          mesh.matrix.multiplyMatrices(inverseParent, leaf.motion).multiply(source.matrixWorld);
          mesh.updateMatrixWorld(true);
        }
      }
    }
    return active && this.progress !== Number(this.opening);
  }
}

export class Gates {
  private readonly gates: Gate[] = [];
  readonly originals = new Set<Mesh>();
  readonly moving: Mesh[] = [];
  private active = false;
  dirty = false;

  constructor(surfaces: Surface[], meshes: readonly Mesh[]) {
    const byAsset = new Map<string, Mesh[]>();
    for (const mesh of meshes) {
      const id = mesh.userData.asset_id;
      if (!id?.endsWith('-gate')) continue;
      if (!byAsset.has(id)) byAsset.set(id, []);
      byAsset.get(id)!.push(mesh);
    }
    for (const [id, parts] of byAsset) {
      const vertex = (name: string, i: number) => new Vector3().fromArray(
        surfaces.find(s => s.asset_id === id && s.component_id === name)!.positions, 3 * i).setY(0);
      let gate: Gate;
      if (id === 'north-east-gate') {
        const a = vertex('stop-main', 0), b = vertex('stop-main', 1);
        gate = new Gate(id, a, b, 3.6);
        // The photo-derived row of rising posts is offset from the portal.
        // Aim for the gap straddling the axis, without hiding any obstacle.
        let left = -Infinity, right = Infinity;
        const corner = new Vector3(), box = new Box3();
        for (const s of surfaces) {
          if (s.asset_id !== id || !/^fx-steel-\d+$/.test(s.component_id)) continue;
          box.makeEmpty();
          for (let i = 0; i < s.positions.length; i += 3) box.expandByPoint(corner.fromArray(s.positions, i));
          const x = box.getCenter(corner).sub(gate.center).dot(gate.axis);
          if (x < 0) left = Math.max(left, x);
          else right = Math.min(right, x);
        }
        if (isFinite(left) && isFinite(right)) gate.approachOffset = (left + right) / 2;
        const jamb = vertex('stop-south', 0);
        // One rigid door, including the crest, retracts behind the south
        // return. The pedestrian lane north of the portal stays open.
        // This edition's survey has a full-depth guide post. Set the walking
        // track just behind its back face; orbit and photo poses stay fixed.
        const inward = new Vector3(gate.axis.z, 0, -gate.axis.x);
        const face = (s: Surface, sign: number) => {
          let end = -Infinity;
          for (let i = 0; i < s.positions.length; i += 3) {
            end = Math.max(end, sign * corner.fromArray(s.positions, i).dot(inward));
          }
          return end;
        };
        const guide = surfaces.find(s => s.asset_id === id && s.component_id === 'stop-post-south');
        const rail = surfaces.find(s => s.asset_id === id && s.component_id === 'stop-main')!;
        const clearance = guide ? Math.max(0, face(guide, 1) + face(rail, -1) + .02) : 0;
        const panel = gate.slider(jamb.clone().sub(b).dot(gate.axis) - .16, inward.multiplyScalar(clearance));
        const wicket = gate.leaf(jamb, SWING);
        for (const mesh of parts) {
          const name = mesh.userData.component_id;
          if (/^(main-gate-|tracery-|monogram-)/.test(name)) gate.bind(mesh, [panel]);
          if (name === 'south-gate' || name === 'south-tracery') gate.bind(mesh, [wicket]);
        }
      } else if (id === 'north-old-gate') {
        const a = vertex('leaf-1-stop', 0), b = vertex('leaf-1-stop', 2);
        const left = vertex('leaf-0-stop', 0), right = vertex('leaf-2-stop', 2);
        gate = new Gate(id, left, right, 2.1);
        const panels = [gate.leaf(left, SWING), gate.leaf(a, SWING), gate.leaf(b, -SWING), gate.leaf(right, -SWING)];
        const fixed = gate.leaf(gate.center, 0);
        const seams = [vertex('leaf-0-stop', 2).lerp(a, .5), a.clone().lerp(b, .5), vertex('leaf-2-stop', 0).lerp(b, .5)];
        for (const mesh of parts) {
          const name = mesh.userData.component_id;
          if (/^(leaf-|openwork$|fx-leaves-|fx-scroll-|fx-lock-filigree$)/.test(name)) gate.bind(mesh, panels, seams);
          if (name === 'fx-lock-rail') gate.bind(mesh, [panels[1]]);
          // The handle shanks share a mesh with the stationary lantern arms.
          if (name === 'fx-trim-rail') gate.bind(mesh, [fixed, panels[1], panels[2], fixed], [a, seams[1], b]);
        }
      } else if (id === 'south-east-gate') {
        const feet = parts.find(p => p.userData.component_id === 'gate-feet')!;
        const w = wheelCenters(feet);
        gate = new Gate(id, w[0], w[8], 2.8);
        const left = gate.leaf(w[2], SWING), right = gate.leaf(w[6], -SWING);
        const panels = [gate.leaf(w[0], SWING), left, gate.leaf(w[3], -2 * SWING, false, left),
          gate.leaf(w[5], 2 * SWING, false, right), right, gate.leaf(w[8], -SWING)];
        const seams = [w[1].lerp(w[2], .5), w[3], w[4], w[5], w[7].lerp(w[6], .5)];
        // Keep each caster whole. The hinge wheel rides the outer panel,
        // the shared center wheel rides the left inner panel.
        const wheellines = seams.map((p, i) => p.clone().addScaledVector(gate.axis, i === 3 ? -.07 : .07));
        gate.bind(feet, panels, wheellines);
        for (const mesh of parts) {
          if (mesh.userData.component_id === 'folding-gates') gate.bind(mesh, panels, seams);
        }
      } else if (id === 'north-south-gate' || id === 'south-north-gate') {
        // These two surveyed poses are already open against the inside jambs.
        const a = vertex('fx-leaf-0', 0), b = vertex('fx-leaf-2', 0);
        gate = new Gate(id, a, b, 3.1);
        const pair = [gate.leaf(a, -Math.PI / 2, true), gate.leaf(b, Math.PI / 2, true)];
        for (const mesh of parts) {
          if (/^fx-(leaf|buttons)-/.test(mesh.userData.component_id)) gate.bind(mesh, pair, [gate.center]);
        }
      } else continue;
      this.gates.push(gate);
      for (const part of gate.parts) {
        this.originals.add(part.source);
        this.moving.push(part.mesh);
      }
    }
  }

  approach(id: string, foot: Vector3, direction: Vector3) {
    const gate = this.gates.find(g => g.id === id);
    gate?.approach(foot, direction);
    return !!gate;
  }

  update(mode: Mode, foot: Vector3, dt: number): boolean {
    const active = mode === 'walk' || mode === 'tour';
    let pending = false;
    for (const gate of this.gates) {
      if (gate.update(mode, foot, dt, this.active !== active)) pending = true;
      this.dirty ||= gate.changed;
    }
    this.active = active;
    return pending;
  }

  dispose() {
    for (const gate of this.gates) for (const { mesh, source } of gate.parts) {
      source.visible = true;
      mesh.removeFromParent();
      if (mesh.geometry !== source.geometry) mesh.geometry.dispose();
      mesh.dispose();
    }
  }
}
