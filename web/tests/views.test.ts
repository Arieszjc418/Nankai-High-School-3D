import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { Box3, Vector3 } from 'three';
import { frameOverview, heading, viewPose } from '../src/views.ts';
import type { CameraSpec } from '../src/schema.d.ts';

const photo: CameraSpec = {
  id: 'photo', name: '投影', width: 1600, height: 900,
  position: [5, 2, 14], target: [15, 2, 14], rotation: [[0, 0, -1], [0, 1, 0], [1, 0, 0]],
  intrinsics: [[1220, 0, 710], [0, 1170, 491], [0, 0, 1]],
};

test('an east-facing calibrated camera maps up and south to the correct shifted photograph pixels', () => {
  const { camera } = viewPose(photo, 1600 / 900);
  const ndc = new Vector3(15, 3, 16).project(camera);
  assert.ok(Math.abs(800 * (1 + ndc.x) - 954) < 1e-6);
  assert.ok(Math.abs(450 * (1 - ndc.y) - 374) < 1e-6);
  assert.ok(Math.abs(heading(camera) - 90) < 1e-6);
});

const plan: CameraSpec = {
  ...photo, intrinsics: null, ortho_scale: 320, rotation: [[1, 0, 0], [0, 0, 1], [0, -1, 0]],
  position: [0, 500, 0], target: [0, 0, 0],
};

test('orthographic scale measures the frame width; north projects up', () => {
  const { camera } = viewPose(plan, 1600 / 900);
  const point = new Vector3(160, 0, -90).project(camera);
  assert.ok(Math.abs(point.x - 1) < 1e-6 && Math.abs(point.y - 1) < 1e-6);
});

test('overview contains both asymmetric courtyards in portrait and landscape without edge cropping', () => {
  const boxes = [new Box3(new Vector3(-12, 0, 14), new Vector3(66, 17, 81)),
    new Box3(new Vector3(-17, 3, -103), new Vector3(14, 52, -4))];
  for (const aspect of [390 / 844, 1440 / 810]) for (const spec of [plan, photo]) {
    const pose = viewPose(spec, aspect);
    frameOverview(pose, boxes);
    let max = 0;
    for (const box of boxes) for (let i = 0; i < 8; i++) {
      const { x, y, z } = new Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y,
        i & 4 ? box.max.z : box.min.z).project(pose.camera);
      assert.ok(z > -1 && z < 1);
      max = Math.max(max, Math.abs(x), Math.abs(y));
    }
    assert.ok(max > 0.9 && max < 0.94, `${aspect}: projected extent ${max}`);
  }
});
