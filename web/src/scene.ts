import {
  Box3, Color, DirectionalLight, EquirectangularReflectionMapping, HemisphereLight, Material, Mesh, NeutralToneMapping,
  PCFShadowMap, PointLight, Raycaster, Scene, Texture, Vector2, Vector3, WebGLRenderer,
  BufferGeometry, CanvasTexture, Fog, Line, LineDashedMaterial, MeshStandardMaterial, SRGBColorSpace,
} from 'three';
import type { Group } from 'three';
import type { Camera } from './views.ts';
import type { MapFeature } from './schema.d.ts';
import { CourtyardLight } from './courtyard-light.ts';
import { Foliage } from './foliage.ts';

function daylight() {
  const sky = document.createElement('canvas');
  sky.width = 512;
  sky.height = 256;
  const ctx = sky.getContext('2d')!;
  const gradient = ctx.createLinearGradient(0, 0, 0, sky.height);
  gradient.addColorStop(0, '#6998c4');
  gradient.addColorStop(.32, '#98c2df');
  gradient.addColorStop(.47, '#d3e4ed');
  gradient.addColorStop(.51, '#edf0ed');
  gradient.addColorStop(.62, '#ecebe4');
  gradient.addColorStop(1, '#d7d5cc');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, sky.width, sky.height);
  const texture = new CanvasTexture(sky);
  texture.colorSpace = SRGBColorSpace;
  texture.mapping = EquirectangularReflectionMapping;
  return texture;
}

export class Studio {
  readonly bounds: Box3[] = [];
  readonly courtyards: Record<'north' | 'south', Box3[]> = { north: [], south: [] };
  readonly renderer: WebGLRenderer;
  readonly scene = new Scene();
  readonly meshes: Mesh[] = [];
  readonly materials = new Set<Material>();
  readonly textures = new Set<Texture>();
  readonly sun = new DirectionalLight();
  readonly sky = new HemisphereLight();
  private readonly fillLight = new PointLight(0xffefd8, 0);
  private bronzeBounce?: Vector3;
  private readonly horizon = daylight();
  private readonly paper = new Color(0xf6f5f0);
  private readonly distanceHaze = new Fog(0xdbe6ed, 64, 470);
  private readonly courtyard = new CourtyardLight();
  private readonly foliage = new Foliage(this.scene, this.courtyard);
  private readonly extent = new Box3();
  private readonly tile = new Vector3();
  private readonly sunDirection = new Vector3();
  readonly radius: number;
  textureBytes = 0;
  cinematic = false;
  fast = false;

  readonly boundaries: Line[] = [];
  constructor(canvas: HTMLCanvasElement, model: Group, map: MapFeature[]) {
    this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.toneMapping = NeutralToneMapping;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    this.scene.background = this.paper;
    this.scene.add(model, this.sun, this.sun.target, this.sky, this.fillLight);
    model.updateMatrixWorld(true);
    const bounds = this.extent;
    model.traverseVisible(object => {
      object.matrixAutoUpdate = false;
      if (!(object instanceof Mesh)) return;
      this.meshes.push(object);
      const box = new Box3().setFromObject(object);
      // Zero-thickness ground markings receive building shadows. At the datum
      // they have no relief to cast, and self-shadow at campus-scale texel sizes.
      object.receiveShadow = true;
      object.castShadow = box.max.y > 0.08;
      if (!box.isEmpty()) {
        if (!this.foliage.add(object)) this.courtyard.include(object, box);
        if (object.userData.component_id === 'fx-portrait-fx-face') {
          // Local plaza bounce under the canopy; no extra fill on distant façades.
          this.bronzeBounce = box.getCenter(new Vector3()).add(new Vector3(1.46, 1.32, 2.46));
        }
        bounds.union(box);
        this.bounds.push(box);
        const asset = object.userData.asset_id;
        if (asset?.startsWith('north-')) this.courtyards.north.push(box);
        if (asset?.startsWith('south-')) this.courtyards.south.push(box);
      }
      if (Array.isArray(object.material)) object.material.forEach(m => this.materials.add(m));
      else this.materials.add(object.material);
    });
    if (bounds.isEmpty()) throw new Error('校园模型不含可见网格');
    // Cartographic overlay only: no picking, collision, shadows, or transfer to the GLB.
    const ink = new LineDashedMaterial({ color: 0x807986, dashSize: 3, gapSize: 1.7, toneMapped: false });
    this.materials.add(ink);
    for (const feature of map) {
      if (!feature.asset_id.endsWith('-boundary')) continue;
      for (const ring of feature.rings) {
        const geom = new BufferGeometry().setFromPoints(ring.map(([x,z]) => new Vector3(x, 0, z)));
        const line = new Line(geom, ink).computeLineDistances();
        this.boundaries.push(line);
        this.scene.add(line);
        this.bounds.push(new Box3().setFromObject(line));
      }
    }
    const anisotropy = Math.min(this.renderer.capabilities.getMaxAnisotropy(), matchMedia('(pointer: coarse)').matches ? 2 : 4);
    for (const material of this.materials) {
      if (material instanceof MeshStandardMaterial) this.courtyard.shade(material);
      for (const value of Object.values(material)) {
        if (value instanceof Texture && !this.textures.has(value)) {
          this.textures.add(value);
          if (value.generateMipmaps) value.anisotropy = anisotropy;
          const image = value.image;
          this.textureBytes += image.width * image.height * 4 * (value.generateMipmaps ? 4 / 3 : 1);
        }
      }
    }
    this.radius = bounds.getSize(new Vector3()).length() * 0.52;
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.scene.onBeforeRender = (renderer, _scene, camera) => {
      if (renderer.getRenderTarget()) return;
      this.fitShadow(camera.position);
      this.foliage.update(camera, this.fast);
    };
    this.light(false);
  }

  private fitShadow(eye: Vector3) {
    // Reuse a single static PCF tile while walking. Only the light moves, never
    // the view camera. Aerial and atlas views retain the whole model's shadow.
    const { sun, tile, radius } = this;
    const local = this.scene.fog && eye.y < 74;
    const r = local ? (eye.y < 30 ? 80 : 152) : radius;
    if (local) tile.set(32 * Math.round(eye.x / 32), 9, 32 * Math.round(eye.z / 32));
    else this.extent.getCenter(tile);
    const shadow = sun.shadow;
    if (tile.equals(sun.target.position) && shadow.camera.right === r && !this.renderer.shadowMap.needsUpdate) return;
    sun.target.position.copy(tile);
    sun.position.copy(this.sunDirection).add(tile);
    sun.target.updateMatrixWorld();
    sun.updateMatrixWorld();
    shadow.normalBias = r * (local ? .0007 : .00034);
    shadow.bias = -r * .00000046;
    shadow.radius = local ? .95 : 1.25;
    Object.assign(shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: .1, far: 3.1 * radius });
    shadow.camera.updateProjectionMatrix();
    this.renderer.shadowMap.needsUpdate = true;
  }

  light(cinematic: boolean) {
    this.cinematic = cinematic;
    this.sun.color.setHex(cinematic ? 0xffce99 : 0xfff7e8);
    this.sunDirection.set(cinematic ? -1.6 : 0.72, cinematic ? 0.7 : 1.35, 1).setLength(this.radius * 2);
    this.renderer.shadowMap.needsUpdate = true;
  }

  atmosphere(camera: Camera, roomTarget?: Vector3) {
    const outdoor = camera.type === 'PerspectiveCamera' && !roomTarget;
    this.scene.background = outdoor ? this.horizon : roomTarget ? this.paper : null;
    this.scene.fog = outdoor ? this.distanceHaze : null;
    this.sun.intensity = this.cinematic ? 3.7 : outdoor ? 3.26 : 2.65;
    this.sky.color.setHex(this.cinematic ? 0xd6e1ff : outdoor ? 0xd2e5ff : 0xe4f1ff);
    this.sky.groundColor.setHex(this.cinematic ? 0xc7aca3 : outdoor ? 0xe2d6c2 : 0xeee3d6);
    this.sky.intensity = roomTarget ? 1.96 : this.cinematic ? 1.48 : outdoor ? 2.12 : 1.86;
    this.courtyard.setExterior(outdoor, this.renderer, this.scene, this.extent);
    // A warm, local key keeps alcoves and furnishings legible behind opaque roofs.
    this.fillLight.visible = !!roomTarget || (outdoor && !!this.bronzeBounce);
    if (roomTarget) {
      const span = Math.max(3, camera.position.distanceTo(roomTarget));
      this.fillLight.position.lerpVectors(camera.position, roomTarget, .44);
      this.fillLight.position.y += span * .27;
      this.fillLight.distance = span * 1.45;
      this.fillLight.intensity = span * span * .52;
    } else if (outdoor && this.bronzeBounce) {
      this.fillLight.position.copy(this.bronzeBounce);
      this.fillLight.distance = 5.6;
      this.fillLight.intensity = this.cinematic ? 27 : 44;
    }
  }

  resize(width: number, height: number) {
    this.renderer.setDrawingBufferSize(width, height, Math.min(devicePixelRatio, this.fast ? 0.85 : 2));
  }

  pick(camera: Camera, x: number, y: number) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ray = new Raycaster();
    ray.setFromCamera(new Vector2(2 * (x - rect.left) / rect.width - 1, 1 - 2 * (y - rect.top) / rect.height), camera);
    return ray.intersectObjects(this.meshes, false)[0];
  }

  dispose() {
    this.sun.shadow.dispose();
    this.foliage.dispose();
    this.courtyard.dispose();
    this.horizon.dispose();
    const geometries = new Set(this.meshes.map(mesh => mesh.geometry));
    for (const mesh of this.meshes) mesh.dispose();
    for (const geometry of geometries) geometry.dispose();
    for (const material of this.materials) material.dispose();
    for (const texture of this.textures) {
      texture.dispose();
      if (typeof ImageBitmap !== 'undefined' && texture.image instanceof ImageBitmap) texture.image.close();
    }
    for (const line of this.boundaries) line.geometry.dispose();
    this.renderer.dispose();
  }
}
