import {
  BufferGeometry, DoubleSide, DynamicDrawUsage, Float32BufferAttribute, Frustum, InstancedBufferAttribute,
  InstancedMesh, Matrix4, MeshLambertMaterial, MeshStandardMaterial, PerspectiveCamera, Quaternion, Sphere, Vector3,
} from 'three';
import type { Camera, Mesh, Scene } from 'three';
import { bough } from './bough.ts';
import type { Species } from './bough.ts';
import type { CourtyardLight } from './courtyard-light.ts';

const drawTile = 64;
const searchTile = 8;
const maxReach = 22;
const triangleBudget = 360_000;
const sprayName = /^fx-spray-fx-leaves-([0-3]|blossom|needle|gold)$/;

// Three narrow forks instead of folding one large atlas across sharp diagonals.
// All three start on the same stem and separate in depth as well as in plan.
function foldedSpray(mask: InstancedBufferAttribute) {
  const geometry = new BufferGeometry();
  const positions = [], normals = [], uv = [], indices = [];
  for (const [dx, dy, dz, width, roll] of [
    [-.245, .68, .15, .26, -.16], [.24, .73, -.14, .26, .14], [0, 1, .04, .31, .055],
  ]) {
    const start = positions.length / 3;
    for (const t of [0, 1]) {
      for (const side of [-1, 0, 1]) {
        const x = dx * t + width * side, y = dy * t - dx * side * .34;
        const z = dz * t + side * roll - Math.abs(side) * .09;
        positions.push(x, y, z);
        normals.push(x * 1.3, y - .39, z * 1.75);
        uv.push(.5 * (side + 1), 1 - t);
      }
    }
    for (let i = start; i < start + 2; i++) indices.push(i, i + 1, i + 3, i + 1, i + 4, i + 3);
  }
  geometry.setIndex(indices);
  geometry.setAttribute('position', new Float32BufferAttribute(positions, 3));
  geometry.setAttribute('uv', new Float32BufferAttribute(uv, 2));
  geometry.setAttribute('normal', new Float32BufferAttribute(normals, 3));
  geometry.setAttribute('detailed', mask);
  geometry.normalizeNormals();
  return geometry;
}

function leafLight(light: CourtyardLight, material: MeshLambertMaterial) {
  light.shade(material);
  const shade = material.onBeforeCompile;
  const view = { value: false };
  material.customProgramCacheKey = () => 'campus-leaf';
  material.onBeforeRender = (_renderer, _scene, camera) => { view.value = camera.layers.isEnabled(0); };
  material.onBeforeCompile = (shader, renderer) => {
    shade(shader, renderer);
    if (material.map) {
      // Only suppress the coarse instance in the main view. Depth, static
      // sun tiles and reflection probes always see the complete, stable grove.
      shader.uniforms.detailView = view;
      shader.vertexShader = `attribute float detailed; uniform bool detailView;\n` +
        shader.vertexShader.replace('#include <project_vertex>', `
          #include <project_vertex>
          if (detailView && detailed > 0.5) gl_Position = vec4(2., 2., 2., 1.);
        `);
      shader.fragmentShader = shader.fragmentShader.replace('#include <normal_fragment_begin>', `
        #include <normal_fragment_begin>
        normal *= faceDirection;
      `);
    } else {
      // Blade-local veins follow the fold. Fade them before the spacing
      // reaches one pixel, including at oblique angles under a canopy.
      shader.vertexShader = 'attribute vec2 blade; varying vec2 vBlade;\n' +
        shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvBlade = blade;');
      shader.fragmentShader = 'varying vec2 vBlade;\n' + shader.fragmentShader.replace('#include <color_fragment>', `
        #include <color_fragment>
        float across = abs(vBlade.y);
        float fork = vBlade.x - across * (.66 + .48 * vBlade.x);
        float pixel = max(fwidth(fork), fwidth(vBlade.y));
        float rib = 1. - smoothstep(0., .012 + pixel, across);
        float vein = 1. - smoothstep(0., .006 + pixel, abs(fract(6. * fork + .5) - .5) / 6.);
        float resolved = step(0., vBlade.x) * (1. - smoothstep(.015, .08, pixel));
        diffuseColor.rgb *= 1. + vec3(.38, .25, .09) * resolved * (.85 * rib + .42 * vein);
      `);
    }
    // The last directional light is the sun, including its shadow factor.
    // Divert part of the front lobe to warm light passing through the leaf.
    shader.fragmentShader = shader.fragmentShader.replace('#include <lights_fragment_end>', `
      #include <lights_fragment_end>
      #if NUM_DIR_LIGHTS > 0
        if (exterior) {
          reflectedLight.directDiffuse *= .68;
          reflectedLight.indirectDiffuse *= .86;
          float transmitted = saturate(-dot(normal, directLight.direction));
          float forward = pow4(saturate(dot(-geometryViewDir, directLight.direction)));
          reflectedLight.directDiffuse += diffuseColor.rgb * directLight.color *
            vec3(1.05, 1.0, 0.75) * transmitted * (0.095 + 0.075 * forward);
        }
      #endif
    `);
  };
  return material;
}

type Prototype = { mesh: InstancedMesh; triangles: number };
type Spray = {
  patch: InstancedMesh; mask: InstancedBufferAttribute; index: number; prototype: Prototype;
  x: number; y: number; z: number; span: number; stagger: number; score: number;
};
type Block = { x: number; z: number; sprays: Spray[] };

export class Foliage {
  private readonly scene: Scene;
  private readonly light: CourtyardLight;
  private readonly twigs: MeshLambertMaterial;
  private readonly patches: InstancedMesh<BufferGeometry, MeshLambertMaterial>[] = [];
  private readonly prototypes = new Map<string, Prototype>();
  private readonly blocks = new Map<string, Block>();
  private readonly candidates: Spray[] = [];
  private readonly selected: Spray[] = [];
  private readonly eye = new Vector3();
  private readonly frustum = new Frustum();
  private readonly sphere = new Sphere();
  private readonly matrix = new Matrix4();
  private readonly projection = new Matrix4();
  private readonly rotation = new Quaternion();
  private widest = 0;
  private fast = false;

  constructor(scene: Scene, light: CourtyardLight) {
    this.scene = scene;
    this.light = light;
    this.twigs = leafLight(light, new MeshLambertMaterial({ vertexColors: true, side: DoubleSide }));
  }

  private prototype(species: Species, variant: number) {
    const key = `${species}-${variant}`;
    let result = this.prototypes.get(key);
    if (!result) {
      const geometry = bough(species, variant);
      const triangles = (geometry.index ?? geometry.attributes.position).count / 3;
      const mesh = new InstancedMesh(geometry, this.twigs, Math.floor(triangleBudget / triangles));
      mesh.name = `shoots-${key}`;
      mesh.count = 0;
      mesh.instanceMatrix.setUsage(DynamicDrawUsage);
      mesh.matrixAutoUpdate = mesh.frustumCulled = false; // culled per spray below
      mesh.receiveShadow = true;
      this.scene.add(mesh);
      result = { mesh, triangles };
      this.prototypes.set(key, result);
    }
    return result;
  }

  add(source: Mesh) {
    const tag = sprayName.exec(source.userData.component_id)?.[1];
    if (!tag || !(source.material instanceof MeshStandardMaterial) || !source.material.map) return false;
    const material = leafLight(this.light, new MeshLambertMaterial({
      map: source.material.map, side: DoubleSide, alphaTest: .31, alphaToCoverage: true,
    }));
    // Source meshes remain in the GLB picking and bounds lists, not in render passes.
    source.visible = false;
    const vertices = source.geometry.attributes.position;
    const tiles = new Map<string, number[]>();
    const root = new Vector3(), tip = new Vector3(), across = new Vector3(), depth = new Vector3();
    const point = (out: Vector3, i: number) => out.fromBufferAttribute(vertices, i).applyMatrix4(source.matrixWorld);
    for (let i = 0; i < vertices.count; i += 4) {
      const mid = point(root, i).lerp(point(tip, i + 2), .5);
      const key = `${Math.floor(mid.x / drawTile)},${Math.floor(mid.z / drawTile)}`;
      let tile = tiles.get(key);
      if (!tile) tiles.set(key, tile = []);
      tile.push(i);
    }
    for (const indices of tiles.values()) {
      const mask = new InstancedBufferAttribute(new Uint8Array(indices.length), 1).setUsage(DynamicDrawUsage);
      const patch = new InstancedMesh(foldedSpray(mask), material, indices.length);
      patch.name = source.name;
      patch.matrixAutoUpdate = false;
      patch.castShadow = patch.receiveShadow = true;
      for (let index = 0; index < indices.length; index++) {
        const i = indices[index];
        // UVs: (0,1), (1,1), (1,0), (0,0). The base is the midpoint of the
        // first edge, not the quad centre. Preserve the original roll and reach.
        point(root, i);
        point(across, i + 1).sub(root);
        root.addScaledVector(across, .5);
        point(tip, i + 2).lerp(point(depth, i + 3), .5).sub(root);
        const width = across.length(), length = tip.length();
        depth.crossVectors(across, tip).setLength(Math.min(width, length));
        patch.setMatrixAt(index, this.matrix.makeBasis(across, tip, depth).setPosition(root));
        const species = tag === 'needle' || tag === 'blossom' ? tag :
          tag === 'gold' || length < 1.05 || root.y < 1 ? 'shrub' : 'plane';
        const variant = tag === 'gold' ? 4 : tag.length === 1 ? Number(tag) : (i / 4) % 4;
        const prototype = this.prototype(species, variant);
        const { x, y, z } = root.addScaledVector(tip, .5);
        const u = Math.floor(x / searchTile), v = Math.floor(z / searchTile);
        const key = `${u},${v}`;
        let block = this.blocks.get(key);
        if (!block) {
          block = { x: (u + .5) * searchTile, z: (v + .5) * searchTile, sprays: [] };
          this.blocks.set(key, block);
        }
        // Deterministic offset spreads transitions across neighbouring shoots.
        const stagger = .86 + .28 * ((i / 4 * .618034) % 1);
        const span = Math.max(width, length);
        this.widest = Math.max(this.widest, span * stagger);
        block.sprays.push({ patch, mask, index, prototype, x, y, z, span, stagger, score: 0 });
      }
      this.patches.push(patch);
      this.light.includeSpray(patch);
      this.scene.add(patch);
    }
    return true;
  }

  update(camera: Camera, fast: boolean) {
    const { eye, frustum, sphere, matrix, projection, candidates, selected } = this;
    const perspective = camera instanceof PerspectiveCamera;
    const lens = camera.projectionMatrix;
    if (this.fast === fast && eye.distanceToSquared(camera.position) < .01 &&
        Math.abs(this.rotation.dot(camera.quaternion)) > .99988 && lens.equals(projection)) return;
    this.fast = fast;
    eye.copy(camera.position);
    this.rotation.copy(camera.quaternion);
    projection.copy(lens);
    camera.updateMatrixWorld();
    frustum.setFromProjectionMatrix(matrix.multiplyMatrices(lens, camera.matrixWorldInverse));
    const scale = lens.elements[5] * (fast ? 2.3 : 3);
    const budget = fast ? triangleBudget / 2 : triangleBudget;
    let total = 0, unchanged = true;
    candidates.length = 0;
    for (const block of this.blocks.values()) {
      if (perspective) {
        if ((eye.x - block.x) ** 2 + (eye.z - block.z) ** 2 > (maxReach + searchTile * .71) ** 2) continue;
      } else if (this.widest * scale * 1.1 < 1) break;
      for (const s of block.sprays) {
        const distance2 = perspective ? (s.x - eye.x) ** 2 + (s.y - eye.y) ** 2 + (s.z - eye.z) ** 2 : 1;
        const reach = s.stagger * (perspective ? Math.min(17.5, Math.max(3.4, s.span * scale)) : s.span * scale);
        // Hysteresis also favours already visible shoots when the budget binds.
        const active = s.mask.getX(s.index);
        const score = reach * reach * (active ? 1.2 : 1) / Math.max(.001, distance2);
        if (score < 1) continue;
        sphere.center.set(s.x, s.y, s.z);
        sphere.radius = s.span + .25 + .04 * Math.sqrt(distance2);
        if (!frustum.intersectsSphere(sphere)) continue;
        s.score = score;
        if (!active) unchanged = false;
        candidates.push(s);
        total += s.prototype.triangles;
      }
    }
    if (unchanged && candidates.length === selected.length && total <= budget) return;
    if (total > budget) candidates.sort((a, b) => b.score - a.score);
    for (const s of selected) {
      s.mask.setX(s.index, 0);
      s.mask.needsUpdate = true;
    }
    selected.length = 0;
    for (const { mesh } of this.prototypes.values()) mesh.count = 0;
    let remaining = budget;
    for (const s of candidates) {
      const { mesh, triangles } = s.prototype;
      if (triangles > remaining) continue;
      remaining -= triangles;
      s.patch.getMatrixAt(s.index, matrix);
      mesh.setMatrixAt(mesh.count++, matrix);
      s.mask.setX(s.index, 1);
      s.mask.needsUpdate = true;
      selected.push(s);
    }
    for (const { mesh } of this.prototypes.values()) {
      if (!mesh.count) continue;
      mesh.instanceMatrix.clearUpdateRanges();
      mesh.instanceMatrix.addUpdateRange(0, mesh.count * 16);
      mesh.instanceMatrix.needsUpdate = true;
    }
  }

  dispose() {
    const materials = new Set<MeshLambertMaterial>([this.twigs]);
    for (const mesh of this.patches) {
      materials.add(mesh.material);
      mesh.geometry.dispose();
      mesh.dispose();
    }
    for (const { mesh } of this.prototypes.values()) {
      mesh.geometry.dispose();
      mesh.dispose();
    }
    for (const material of materials) material.dispose();
  }
}
