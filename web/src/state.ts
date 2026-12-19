import { MathUtils, PerspectiveCamera, Vector2, Vector3 } from 'three';
import { Navigation, RUN_SPEED } from './navigation.ts';
import { Gates } from './gates.ts';
import { WalkGeometry } from './walk-geometry.ts';
import type { Mesh } from 'three';
import type { CameraSpec, CampusManifest, Route } from './schema.d.ts';
import type { Pose } from './views.ts';

export type Mode = 'orbit' | 'walk' | 'tour' | 'compare';
const EYE_HEIGHT = 1.68, WALK_SPEED = 6.4, TOUR_SPEED = 4.4;

export class ViewerState {
  readonly navigation: Navigation;
  readonly gates: Gates;
  private readonly world: WalkGeometry;
  readonly routes = new Map<Route, string | null>();
  readonly eye = new PerspectiveCamera(65, 1, 0.12, 1200);
  readonly foot = new Vector3();
  readonly keys = new Set<string>();
  sprint = 0;
  readonly stick = new Vector2();
  private readonly direction = new Vector3();
  private readonly ahead = new Vector3();
  private readonly up = new Vector3(0, 1, 0);
  private length = 0;
  private primary: Exclude<Mode, 'compare'> = 'orbit';
  view: CameraSpec;
  pose: Pose;
  comparison: Pose | null = null;
  route: Route | null = null;
  progress = 0;
  playing = false;
  cinematic = false;
  modified = false;

  constructor(manifest: CampusManifest, view: CameraSpec, pose: Pose, meshes: readonly Mesh[] = []) {
    this.navigation = new Navigation(manifest);
    this.gates = new Gates(manifest.navigation.surfaces, meshes);
    this.world = new WalkGeometry(meshes, this.gates);
    this.view = view;
    this.pose = pose;
    this.eye.rotation.order = 'YXZ';
    for (const route of manifest.routes) this.routes.set(route, this.navigation.testRoute(route));
  }

  // Comparison is an overlay. It never overwrites the orbit rig or the player’s pose, light or clock.
  get mode(): Mode { return this.comparison ? 'compare' : this.primary; }
  get camera() { return this.comparison?.camera ?? (this.primary === 'orbit' ? this.pose.camera : this.eye); }
  get focus() { return this.comparison?.target ?? (this.primary === 'orbit' ? this.pose.target : this.foot); }

  stop() {
    this.keys.clear();
    this.stick.set(0, 0);
    this.sprint = 0;
  }

  orbit() {
    this.primary = 'orbit';
    this.gates.update('orbit', this.foot, 0);
    this.route = null;
    this.playing = false;
    this.stop();
  }

  // Test the actual floor and capsule before changing any player state. A
  // missing room must never silently send the walker to the roof or street.
  teleport(view: CameraSpec): boolean {
    if (this.mode !== 'walk') return false;
    const foot = this.navigation.fromEye(this.ahead.fromArray(view.position), this.world);
    if (!foot) return false;
    this.stop();
    this.view = view;
    this.modified = false;
    this.foot.copy(foot);
    this.updateEye();
    this.direction.fromArray(view.target).sub(this.eye.position);
    const { x, y, z } = this.direction;
    this.eye.rotation.set(MathUtils.clamp(Math.atan2(y, Math.hypot(x, z)), -.4, .4), Math.atan2(-x, -z), 0);
    this.step(0);
    return true;
  }

  walk(): boolean {
    // Use the same verified start and heading as a tour takeover. Never move
    // a player who is already on a tour or has chosen their own orbit focus.
    if (this.primary === 'orbit' && !this.modified) {
      for (const route of this.routes.keys()) {
        if (route.id === this.view.id && this.tour(route)) break;
      }
    }
    if (this.primary === 'tour') {
      this.playing = false;
      this.route = null;
    } else {
      if (this.modified || !this.view.asset_id || !this.gates.approach(this.view.asset_id, this.foot, this.direction)) {
        const point = this.navigation.fromEye(this.pose.camera.position, this.world) ?? this.navigation.spawn(this.view.id);
        if (!point) return false;
        this.foot.copy(point);
        this.direction.subVectors(this.pose.target, point);
      }
      this.eye.rotation.set(0, Math.hypot(this.direction.x, this.direction.z) < 0.1
        ? Math.atan2(-this.pose.camera.matrixWorld.elements[2], this.pose.camera.matrixWorld.elements[0])
        : Math.atan2(-this.direction.x, -this.direction.z), 0);
      this.updateEye();
    }
    this.primary = 'walk';
    this.step(0);
    return true;
  }

  tour(route: Route): boolean {
    if (this.routes.get(route) !== null) return false;
    this.primary = 'tour';
    this.route = route;
    this.length = 0;
    this.stop();
    for (let i = 1; i < route.points.length; i++) {
      this.length += this.ahead.fromArray(route.points[i]).distanceTo(this.direction.fromArray(route.points[i - 1]));
    }
    this.playing = true;
    this.seek(0);
    return true;
  }

  seek(progress: number) {
    if (!this.route) return;
    this.progress = MathUtils.clamp(progress, 0, 1);
    if (this.progress === 1) this.playing = false;
    this.navigation.sample(this.route, this.progress, this.foot);
    // Smooth the sightline only. The feet must follow the original polyline even at sharp turns.
    const span = Math.min(0.25, 1.3 / this.length);
    this.navigation.sample(this.route, this.progress - span, this.direction);
    this.navigation.sample(this.route, this.progress + span, this.ahead);
    this.direction.subVectors(this.ahead, this.direction);
    this.eye.rotation.set(MathUtils.clamp(Math.atan2(this.direction.y, Math.hypot(this.direction.x, this.direction.z)), -0.55, 0.55),
      Math.atan2(-this.direction.x, -this.direction.z), 0);
    this.updateEye();
  }

  private updateEye(dt?: number) {
    const target = this.foot.y + EYE_HEIGHT;
    const position = this.eye.position;
    // Filter only the free walk camera, never the collision probe or sampled route.
    // Bound lag even when several risers are crossed in a single frame.
    let y = target;
    if (dt !== undefined && target !== position.y) {
      y = MathUtils.clamp(MathUtils.damp(position.y, target, 18, dt), target - .2, target + .2);
      if (Math.abs(y - target) < .001) y = target;
    }
    position.set(this.foot.x, y, this.foot.z);
    return y !== target;
  }

  step(dt: number): boolean {
    let moving = false;
    if (this.mode === 'tour' && this.playing) {
      this.seek(this.progress + Math.min(dt, 0.1) * TOUR_SPEED / this.length);
      moving = this.playing;
    } else if (this.mode === 'walk') {
      const k = this.keys;
      const x = this.stick.x + Number(k.has('d') || k.has('arrowright')) - Number(k.has('a') || k.has('arrowleft'));
      const z = this.stick.y + Number(k.has('s') || k.has('arrowdown')) - Number(k.has('w') || k.has('arrowup'));
      if (x || z) {
        const pace = k.has('shift') ? RUN_SPEED : MathUtils.lerp(WALK_SPEED, RUN_SPEED, this.sprint);
        const speed = pace / Math.max(1, Math.hypot(x, z));
        this.direction.set(x * speed, 0, z * speed).applyAxisAngle(this.up, this.eye.rotation.y);
        this.navigation.move(this.foot, this.direction, dt, this.world);
        moving = true;
      }
      moving = this.updateEye(dt) || moving;
    }
    const animating = this.gates.update(this.mode, this.foot, dt);
    if (this.gates.dirty) this.world.doors.invalidate();
    return moving || animating;
  }
}
