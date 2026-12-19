import { MathUtils, OrthographicCamera } from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { Comparison } from './compare.ts';
import { Studio } from './scene.ts';
import { ViewerState } from './state.ts';
import { fitOrbitDepth, frameOverview, viewPose } from './views.ts';
import type { CampusManifest, CameraSpec } from './schema.d.ts';
import type { Group } from 'three';

export class Viewer extends EventTarget {
  readonly studio: Studio;
  readonly state: ViewerState;
  readonly comparison: Comparison;
  readonly orbit: OrbitControls;
  readonly stage = document.querySelector<HTMLElement>('#stage')!;
  readonly frame = document.querySelector<HTMLElement>('#frame')!;
  readonly canvas = document.querySelector<HTMLCanvasElement>('#campus')!;
  readonly observer: ResizeObserver;
  private readonly portrait?: CameraSpec;
  private readonly rooms = new Set(['hall', 'classroom', 'reading']);
  readonly metrics = { calls: 0, triangles: 0, textureBytes: 0, startupMs: 0, routeFrames: 0, routeMs: 0 };
  private pending = 0;
  private last = 0;
  private ratio = 0;
  private resizePending = true;
  private capturing = false;

  constructor(model: Group, manifest: CampusManifest) {
    super();
    const home = manifest.views.find(view => view.id === 'campus');
    if (!home) throw new Error('缺少双院总览机位');
    this.portrait = manifest.views.find(v => v.id === 'campus-portrait');
    const interiors = new Set(manifest.assets.filter(a => a.kind === 'interior').map(a => a.id));
    for (const v of manifest.views) if (v.asset_id && interiors.has(v.asset_id)) this.rooms.add(v.id);
    this.studio = new Studio(this.canvas, model, manifest.map);
    this.metrics.textureBytes = Math.round(this.studio.textureBytes);
    this.comparison = new Comparison(manifest);
    this.ratio = this.stage.clientWidth / this.stage.clientHeight;
    const pose = viewPose(home, this.ratio);
    this.state = new ViewerState(manifest, home, pose, this.studio.meshes);
    this.orbit = new OrbitControls(pose.camera, this.canvas);
    this.orbit.minDistance = 0.6;
    this.orbit.maxDistance = Math.max(2000, this.studio.radius * 10);
    this.orbit.minZoom = 0.02;
    this.orbit.maxZoom = 500;
    this.orbit.maxPolarAngle = Math.PI / 2;
    this.orbit.addEventListener('change', () => {
      this.state.modified = true;
      this.request();
    });
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(this.stage);
    this.select(home);
    this.resize();
  }

  select(view: CameraSpec) {
    this.state.orbit();
    this.state.view = view;
    this.state.modified = false;
    this.setPose();
    this.changed();
  }

  teleport(view: CameraSpec) {
    if (!this.state.teleport(view)) return false;
    this.setPose();
    this.changed();
    return true;
  }

  private setPose() {
    const { state, orbit } = this;
    const { id } = state.view;
    const bounds = id === 'campus' ? this.studio.bounds :
      id === 'north' || id === 'south' ? this.studio.courtyards[id] : null;
    const portrait = bounds?.length && this.ratio < 1 && this.portrait;
    const pose = viewPose(portrait || state.view, this.ratio);
    if (bounds?.length) frameOverview(pose, bounds);
    if (state.modified) {
      pose.camera.position.copy(state.pose.camera.position);
      pose.camera.quaternion.copy(state.pose.camera.quaternion);
      pose.target.copy(state.pose.target);
      if (pose.camera instanceof OrthographicCamera) {
        pose.camera.zoom = state.pose.camera.zoom;
        pose.camera.updateProjectionMatrix();
      }
    }
    state.pose = pose;
    orbit.object = pose.camera;
    orbit.target.copy(pose.target);
    pose.target = orbit.target;
  }

  resize() {
    this.resizePending = true;
    this.request();
  }

  private fitFrame() {
    const { stage, state, frame } = this;
    let width = stage.clientWidth, height = stage.clientHeight;
    if (!width || !height) return;
    if (state.comparison) {
      const view = this.comparison.view!;
      const scale = Math.min(width / view.width, height / view.height);
      width = Math.round(view.width * scale);
      height = Math.round(view.height * scale);
    } else {
      const ratio = width / height;
      if (this.ratio !== ratio) {
        this.ratio = ratio;
        this.setPose();
      }
      state.eye.aspect = ratio;
      state.eye.updateProjectionMatrix();
    }
    frame.style.width = state.comparison ? `${width}px` : '';
    frame.style.height = state.comparison ? `${height}px` : '';
    this.studio.resize(width, height);
  }

  get overview() {
    return this.state.mode === 'orbit' && ['campus', 'campus-portrait', 'plan', 'north', 'south', 'layout'].includes(this.state.view.id);
  }

  changed() {
    const { state, studio } = this;
    this.last = 0;
    this.orbit.enabled = state.mode === 'orbit';
    const atlas = this.overview;
    for (const line of studio.boundaries) line.visible = atlas;
    const cinematic = state.mode !== 'compare' && state.cinematic;
    if (studio.cinematic !== cinematic) studio.light(cinematic);
    const indoors = state.mode === 'orbit' && this.rooms.has(state.view.id);
    studio.atmosphere(state.camera, indoors ? state.pose.target : undefined);
    this.dispatchEvent(new Event('change'));
    this.request();
  }

  zoom(factor: number) {
    const { camera, target } = this.state.pose;
    if (camera instanceof OrthographicCamera) {
      camera.zoom = MathUtils.clamp(camera.zoom / factor, this.orbit.minZoom, this.orbit.maxZoom);
      camera.updateProjectionMatrix();
    } else {
      const distance = MathUtils.clamp(camera.position.distanceTo(target) * factor, this.orbit.minDistance, this.orbit.maxDistance);
      camera.position.sub(target).setLength(distance).add(target);
    }
    this.state.modified = true;
    this.request();
  }

  focus(x: number, y: number) {
    const { state } = this;
    if (state.mode !== 'orbit') return;
    const hit = this.studio.pick(state.camera, x, y);
    if (!hit) return;
    state.camera.position.sub(state.focus).add(hit.point);
    state.focus.copy(hit.point);
    this.zoom(0.5);
  }

  look(dx: number, dy: number, radiansPerPixel: number) {
    const { rotation } = this.state.eye;
    rotation.set(MathUtils.clamp(rotation.x - dy * radiansPerPixel, -1.48, 1.48),
      rotation.y - dx * radiansPerPixel, 0);
    this.request();
  }

  capture() {
    this.capturing = true;
    this.request();
  }

  request() {
    if (!this.pending) this.pending = requestAnimationFrame(this.draw);
  }

  private draw = (now: number) => {
    this.pending = 0;
    const { state, studio, metrics } = this;
    // Resizing clears WebGL. Do it in the draw's animation frame, never in
    // the ResizeObserver callback between a rendered frame and its paint.
    if (this.resizePending) {
      this.resizePending = false;
      this.fitFrame();
    }
    const elapsed = this.last ? now - this.last : 0;
    if (state.mode === 'tour' && state.playing && elapsed > 0) {
      metrics.routeFrames++;
      metrics.routeMs += elapsed;
    }
    const continuous = state.step(elapsed / 1000);
    if (state.gates.dirty) {
      studio.renderer.shadowMap.needsUpdate = true;
      state.gates.dirty = false;
    }
    this.last = continuous ? now : 0;
    if (state.mode === 'orbit' && !state.comparison) fitOrbitDepth(state.camera, studio.bounds);
    studio.renderer.render(studio.scene, state.camera);
    const { calls, triangles } = studio.renderer.info.render;
    metrics.calls = calls;
    metrics.triangles = triangles;
    if (!metrics.startupMs) {
      metrics.startupMs = Math.round(performance.now());
      document.body.dataset.ready = 'true';
    }
    if (this.capturing) {
      this.capturing = false;
      // Keep exported plates opaque, without the interactive grid or labels.
      let plate = this.canvas;
      if (!studio.scene.background) {
        plate = document.createElement('canvas');
        plate.width = this.canvas.width;
        plate.height = this.canvas.height;
        const ctx = plate.getContext('2d')!;
        ctx.fillStyle = '#f6f5f0';
        ctx.fillRect(0, 0, plate.width, plate.height);
        ctx.drawImage(this.canvas, 0, 0);
      }
      plate.toBlob(blob => {
        if (!blob) { this.dispatchEvent(new Event('captureerror')); return; }
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = 'Nankai-Campus.png';
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      });
    }
    this.dispatchEvent(new Event('draw'));
    if (continuous) this.request();
  };

  dispose() {
    cancelAnimationFrame(this.pending);
    this.observer.disconnect();
    this.orbit.dispose();
    this.state.gates.dispose();
    this.state.navigation.dispose();
    this.studio.dispose();
  }
}
