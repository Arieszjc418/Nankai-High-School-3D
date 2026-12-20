import { Box3, Matrix4, OrthographicCamera, PerspectiveCamera, Vector3 } from 'three';
import type { CameraSpec } from './schema.d.ts';

export type Camera = PerspectiveCamera | OrthographicCamera;
export type Pose = { camera: Camera; target: Vector3 };

const nearLimit = 0.14;

// World-from-camera rows in the public frame. Store the calibrated projection, not a guessed FOV.
export function viewPose(view: CameraSpec, aspect: number): Pose {
  const { rotation: [x, y, z], width, height, intrinsics: k, ortho_scale: scale } = view;
  const frameAspect = width / height;
  let camera: Camera;
  if (scale != null) {
    const w = scale * Math.max(1, aspect / frameAspect) / 2;
    camera = new OrthographicCamera(-w, w, w / aspect, -w / aspect, 0.02, 4000);
  } else {
    if (!k) throw new Error(`缺少相机内参：${view.name}`);
    const sx = Math.min(1, frameAspect / aspect);
    const sy = Math.min(1, aspect / frameAspect);
    const fov = Math.atan(height / (2 * sy * k[1][1])) * 360 / Math.PI;
    camera = new PerspectiveCamera(fov, aspect, nearLimit, 4000);
    const m = camera.projectionMatrix.elements;
    m[0] = 2 * sx * k[0][0] / width;
    m[4] = -2 * sx * k[0][1] / width;
    m[5] = 2 * sy * k[1][1] / height;
    m[8] = sx * (1 - 2 * k[0][2] / width);
    m[9] = sy * (2 * k[1][2] / height - 1);
    camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  }
  camera.position.fromArray(view.position);
  camera.quaternion.setFromRotationMatrix(new Matrix4().set(
    ...x, 0, ...y, 0, ...z, 0, 0, 0, 0, 1,
  )).normalize();
  camera.updateMatrixWorld();
  return { camera, target: new Vector3(...view.target) };
}

// A street-level near plane cannot resolve 4 mm of paint from an aerial view.
// Fit the empty space in front of the lens, including the longest corner ray.
export function fitOrbitDepth(camera: Camera, bounds: readonly Box3[]) {
  if (!(camera instanceof PerspectiveCamera)) return;
  const m = camera.projectionMatrix.elements;
  const dy = (1 + Math.abs(m[9])) / m[5];
  const dx = (1 + Math.abs(m[8]) + dy * Math.abs(m[4])) / m[0];
  const ray = Math.sqrt(1 + dx * dx + dy * dy);
  let distance = camera.far;
  for (const box of bounds) {
    distance = Math.min(distance, box.distanceToPoint(camera.position));
    if (distance <= nearLimit * ray) break;
  }
  const near = Math.max(nearLimit, .9 * distance / ray);
  if (near === camera.near) return;
  // updateProjectionMatrix() would discard calibrated shift and skew.
  camera.near = near;
  m[10] = -(camera.far + near) / (camera.far - near);
  m[14] = -2 * camera.far * near / (camera.far - near);
  camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
}

// Fit only the interactive overview. All photo views keep their original centre and scale.
export function frameOverview(pose: Pose, bounds: readonly Box3[]) {
  const { camera, target } = pose;
  const inverse = camera.quaternion.clone().invert();
  const p = new Vector3();
  const local = new Box3();
  const margin = 0.93;
  const m = camera.projectionMatrix.elements;
  let right = -Infinity, left = -Infinity, top = -Infinity, bottom = -Infinity;
  for (const { min, max } of bounds) {
    for (let i = 0; i < 8; i++) {
      p.set(i & 1 ? min.x : max.x, i & 2 ? min.y : max.y, i & 4 ? min.z : max.z).applyQuaternion(inverse);
      local.expandByPoint(p);
      if (camera instanceof PerspectiveCamera) {
        const x = p.x * m[0] + p.y * m[4];
        const y = p.y * m[5];
        // Half-space constraints in camera axes: translated vertices must lie inside all four sides.
        right = Math.max(right, x + p.z * (margin + m[8]));
        left = Math.max(left, -x + p.z * (margin - m[8]));
        top = Math.max(top, y + p.z * (margin + m[9]));
        bottom = Math.max(bottom, -y + p.z * (margin - m[9]));
      }
    }
  }
  local.getCenter(target);
  let distance = camera.position.distanceTo(new Vector3().copy(target).applyQuaternion(camera.quaternion));
  if (camera instanceof OrthographicCamera) {
    local.getSize(p);
    camera.zoom = margin * Math.min((camera.right - camera.left) / p.x, (camera.top - camera.bottom) / p.y);
    camera.updateProjectionMatrix();
    distance = Math.max(distance, p.z / 2 + 1);
  } else {
    const depth = Math.max((right + left) / (2 * margin), (top + bottom) / (2 * margin), local.max.z + 1);
    target.y = ((top - bottom) / 2 - depth * m[9]) / m[5];
    target.x = ((right - left) / 2 - depth * m[8] - target.y * m[4]) / m[0];
    distance = depth - target.z;
  }
  camera.position.copy(target);
  camera.position.z += distance;
  camera.position.applyQuaternion(camera.quaternion);
  target.applyQuaternion(camera.quaternion);
  camera.updateMatrixWorld();
}

export function heading(camera: Camera) {
  const m = camera.matrixWorld.elements;
  // The projected right axis stays defined even at a vertical plan view.
  return Math.atan2(m[2], m[0]) * 180 / Math.PI;
}
