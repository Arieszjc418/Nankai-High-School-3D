import { Box3, Triangle, Vector3 } from 'three';
import type { Mesh } from 'three';
import type { Gates } from './gates.ts';

// The navigation proxies document routes; they are not the walls of the
// rendered campus. Keep just the visible faces near the walker, not a second
// campus-sized triangle tree. Animated leaves use a separate, invalidable cache.
class Neighborhood {
  private readonly meshes: readonly Mesh[];
  private readonly region = new Box3();
  private readonly bounds = new Box3();
  private readonly triangle = new Triangle();
  private readonly faces: Triangle[] = [];
  private count = 0;

  constructor(meshes: readonly Mesh[]) {
    this.meshes = meshes;
  }

  invalidate() { this.region.makeEmpty(); }

  private collect(point: Vector3) {
    this.region.min.set(point.x - 2, point.y - 1, point.z - 2);
    this.region.max.set(point.x + 2, point.y + 1, point.z + 2);
    const area = this.region.clone().expandByScalar(.3);
    area.max.y += 2;
    const { triangle, bounds } = this;
    const { a, b, c } = triangle;
    this.count = 0;
    for (const mesh of this.meshes) {
      if (!mesh.visible) continue;
      const { geometry, matrixWorld } = mesh;
      if (!geometry.boundingBox) geometry.computeBoundingBox();
      bounds.copy(geometry.boundingBox!).applyMatrix4(matrixWorld);
      if (!area.intersectsBox(bounds)) continue;
      const { index, attributes: { position } } = geometry;
      for (let i = 0; i < (index?.count ?? position.count); i += 3) {
        a.fromBufferAttribute(position, index ? index.getX(i) : i).applyMatrix4(matrixWorld);
        b.fromBufferAttribute(position, index ? index.getX(i + 1) : i + 1).applyMatrix4(matrixWorld);
        c.fromBufferAttribute(position, index ? index.getX(i + 2) : i + 2).applyMatrix4(matrixWorld);
        bounds.min.copy(a).min(b).min(c);
        bounds.max.copy(a).max(b).max(c);
        if (!area.intersectsBox(bounds) || !area.intersectsTriangle(triangle)) continue;
        (this.faces[this.count++] ??= new Triangle()).copy(triangle);
      }
    }
  }

  nearby(point: Vector3, radius: number, height: number, out: Triangle[]) {
    if (!this.region.containsPoint(point)) this.collect(point);
    const { x, y, z } = point;
    for (let i = 0; i < this.count; i++) {
      const tri = this.faces[i], { a, b, c } = tri;
      if (Math.max(a.x, b.x, c.x) < x - radius || Math.min(a.x, b.x, c.x) > x + radius ||
          Math.max(a.z, b.z, c.z) < z - radius || Math.min(a.z, b.z, c.z) > z + radius ||
          Math.max(a.y, b.y, c.y) <= y || Math.min(a.y, b.y, c.y) > y + height) continue;
      out.push(tri);
    }
  }
}

export class WalkGeometry {
  private readonly fixed: Neighborhood;
  readonly doors: Neighborhood;

  constructor(meshes: readonly Mesh[], gates: Gates) {
    this.fixed = new Neighborhood(meshes.filter(mesh => {
      const material = mesh.material;
      // Cutout cards are not rectangular obstacles. Do not infer solids from
      // an alpha mask, invisible material or multi-material group boundary.
      return !gates.originals.has(mesh) && !Array.isArray(material) && material.visible &&
        material.opacity > 0 && !material.alphaTest && !('alphaMap' in material && material.alphaMap);
    }));
    this.doors = new Neighborhood(gates.moving);
  }

  nearby(point: Vector3, radius: number, height: number, out: Triangle[]) {
    this.fixed.nearby(point, radius, height, out);
    this.doors.nearby(point, radius, height, out);
  }
}
