import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { Box3, BoxGeometry, Group, Mesh, Vector3 } from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { Gates } from '../src/gates.ts';
import { ViewerState } from '../src/state.ts';
import { viewPose } from '../src/views.ts';
import type { CampusManifest } from '../src/schema.d.ts';

const data: CampusManifest = {
  schema_version: 1, assets: [], attribution: '', map: [], media: [], notice: '', unavailable: {},
  frame: { origin: 'test', origin_lonlat: [0, 0], unit: 'm', crs: 'EPSG:32650', blender: 'E,N,H', gltf: 'E,H,-N' },
  views: [{ id: 'campus', name: '平面', width: 100, height: 100, position: [0, 8, 0], target: [0, 0, 0],
    rotation: [[1, 0, 0], [0, 0, 1], [0, -1, 0]], ortho_scale: 10 }],
  navigation: { surfaces: [{ asset_id: 'floor', component_id: 'slab', role: 'walkable',
    positions: [-4, 0, -4, -4, 0, 4, 4, 0, 4, 4, 0, -4], indices: [0, 1, 2, 2, 3, 0] }] },
  routes: [
    { id: 'turn', name: '转角', points: [[-2, 0, 0], [0, 0, 0], [0, 0, -2]], reason: null },
    { id: 'gap', name: '越界', points: [[0, 0, 0], [8, 0, 0]], reason: null },
    { id: 'unknown', name: '缺证', points: [], reason: '资料不足' },
  ],
};

test('manual approach opens all trim, holds the gate during passage and closes after leaving from either side', () => {
  const asset_id = 'north-east-gate';
  const view = { ...data.views[0], id: 'gate', asset_id };
  const portal: CampusManifest = { ...data, views: [view], routes: [], navigation: { surfaces: [
    ...data.navigation.surfaces,
    ...([['stop-main', -3, 3], ['stop-south', -4.5, -3.2]] as const).map(([component_id, left, right]) => ({
      asset_id, component_id, role: 'collision' as const,
      positions: [left, 0, 0, right, 0, 0, right, 2, 0, left, 2, 0],
      indices: [0, 1, 2, 0, 2, 3],
    })),
  ] } };
  const frame = new Group();
  frame.position.x = 7;
  const part = (component_id: string, width: number, x: number, z = 0) => {
    const mesh = new Mesh(new BoxGeometry(width, 1.8, .08));
    mesh.position.set(x - frame.position.x, .9, z);
    mesh.userData = { asset_id, component_id };
    frame.add(mesh);
    return mesh;
  };
  const rail = part('main-gate-rails', 6, 0), badge = part('monogram-inlay', .3, .5, .06);
  const pier = part('gate-south-post', .2, -3.1), wicket = part('south-tracery', 1.3, -3.85);
  frame.updateMatrixWorld();
  const state = new ViewerState(portal, view, viewPose(view, 1), [rail, badge, pier, wicket]);
  const visibleBounds = (source: Mesh) => {
    const box = new Box3();
    for (const o of frame.children) {
      if (o.visible && o.userData.component_id === source.userData.component_id) box.expandByObject(o, true);
    }
    assert.ok(!box.isEmpty());
    return box;
  };
  const closedRail = visibleBounds(rail), staticPier = visibleBounds(pier);
  const travel = (key: string, frames: number, run = false) => {
    if (run) state.keys.add('shift');
    state.keys.add(key);
    for (let i = 0; i < frames; i++) state.step(.05);
    state.keys.clear();
  };
  try {
    assert.ok(state.walk());
    assert.ok(visibleBounds(rail).equals(closedRail));
    travel('w', 8);
    const opening = visibleBounds(rail).min.z;
    assert.ok(opening < -.1 && opening > -2.8);
    // Releasing the key must not stop rendering midway through the swing.
    for (let i = 0; i < 10; i++) state.step(.1);
    assert.ok(visibleBounds(rail).min.z < -2.9);
    assert.ok(visibleBounds(badge).min.x > 2.5);
    assert.ok(visibleBounds(wicket).max.x < -4.2);
    assert.ok(visibleBounds(pier).equals(staticPier));
    travel('w', 25);
    assert.ok(Math.abs(state.foot.z) < .1);
    const crossing = state.foot.clone(), openRail = visibleBounds(rail);
    state.comparison = viewPose(view, 1);
    state.step(60);
    assert.ok(visibleBounds(rail).equals(closedRail));
    state.comparison = null;
    state.step(0);
    assert.ok(state.foot.equals(crossing) && visibleBounds(rail).equals(openRail));
    travel('w', 6);
    // The swung panel itself is solid, not a disabled collision proxy.
    travel('d', 16);
    assert.ok(state.foot.x > 2 && state.foot.x < 2.75);
    travel('a', 11);
    travel('w', 36);
    assert.ok(state.foot.z < -8);
    for (let i = 0; i < 10; i++) state.step(.1);
    assert.ok(visibleBounds(rail).equals(closedRail));
    travel('s', 18, true);
    assert.ok(state.foot.z > -2 && visibleBounds(rail).equals(openRail));
    travel('s', 24, true);
    assert.ok(state.foot.z > 8);
    for (let i = 0; i < 10; i++) state.step(.1);
    assert.ok(visibleBounds(rail).equals(closedRail));
    state.orbit();
    state.step(0);
    assert.ok(rail.visible && badge.visible && wicket.visible && pier.visible);
    assert.ok(state.pose.camera.position.equals(new Vector3(...view.position)));
  } finally {
    state.gates.dispose();
    state.navigation.dispose();
  }
});

test('Erwei Road leaves close from their authored open pose without altering the survey or photo pose', () => {
  const asset_id = 'south-north-gate';
  const frame = new Group();
  const source = new Mesh(mergeGeometries([-2, 2].map(x => new BoxGeometry(.08, 2, 2).translate(x, 1, -1))));
  source.userData = { asset_id, component_id: 'fx-leaf-fx-metal' };
  frame.add(source);
  frame.updateMatrixWorld();
  const gates = new Gates([-2, 2].map((x, i) => ({
    asset_id, component_id: `fx-leaf-${i * 2}`, role: 'collision',
    positions: [x, 0, 0, x, 0, -2, x, 2, -2, x, 2, 0], indices: [0, 1, 2, 0, 2, 3],
  })), [source]);
  const foot = new Vector3(0, 0, 10);
  gates.update('walk', foot, 0);
  const left = gates.moving[0];
  const bounds = new Box3().setFromObject(left, true);
  assert.ok(Math.abs(bounds.max.x) < .01 && bounds.min.z > -.05);
  gates.update('compare', foot, 1);
  assert.ok(source.visible && !left.visible);
  assert.ok(new Box3().setFromObject(source).min.z < -1.99);
  gates.update('walk', foot, 0);
  assert.ok(bounds.equals(new Box3().setFromObject(left, true)));
  gates.update('tour', foot.set(0, 0, 0), 0);
  assert.ok(new Box3().setFromObject(left, true).max.x < -1.95);
  gates.dispose();
});

test('folding gate clears its central passage without splitting any caster across the folding joints', () => {
  const frame = new Group();
  const wheels = [6, 4.6, 4, 2, 0, -2, -4, -4.6, -6];
  const feet = new Mesh(mergeGeometries(wheels.map(z => new BoxGeometry(.06, .1, .06).translate(0, .05, z))));
  const grille = new Mesh(new BoxGeometry(.05, 2, 12).translate(0, 1.1, 0));
  feet.userData = { asset_id: 'south-east-gate', component_id: 'gate-feet' };
  grille.userData = { asset_id: 'south-east-gate', component_id: 'folding-gates' };
  frame.add(feet, grille);
  frame.updateMatrixWorld();
  const gates = new Gates([], [feet, grille]);
  gates.update('walk', new Vector3(), 0);
  let wheelIndices = 0;
  for (const part of gates.moving) {
    const box = new Box3().setFromObject(part, true);
    assert.ok(box.min.z > 3 || box.max.z < -3);
    if (part.userData.component_id === 'gate-feet') {
      wheelIndices += part.geometry.index!.count;
      assert.ok(Math.abs(box.min.y) < 1e-6 && Math.abs(box.max.y - .1) < 1e-6);
    }
  }
  assert.equal(wheelIndices, feet.geometry.index!.count);
  gates.dispose();
});

test('unsupported tours cannot replace a valid one; compare freezes progression and takeover keeps the exact corner', () => {
  const view = data.views[0];
  const state = new ViewerState(data, view, viewPose(view, 1));
  try {
    assert.equal(state.tour(data.routes[0]), true);
    state.seek(0.5);
    assert.equal(state.foot.length(), 0);
    const camera = state.camera;
    assert.equal(state.tour(data.routes[1]), false);
    assert.equal(state.tour(data.routes[2]), false);
    state.comparison = viewPose(view, 1);
    state.step(120);
    assert.equal(state.progress, 0.5);
    assert.notEqual(state.camera, camera);
    state.comparison = null;
    assert.equal(state.mode, 'tour');
    assert.equal(state.camera, camera);
    assert.equal(state.playing, true);
    state.walk();
    assert.equal(state.mode, 'walk');
    assert.equal(state.foot.length(), 0);
    state.keys.add('w');
    state.step(1 / 60);
    assert.ok(state.foot.x > 0 && state.foot.z < 0);
    assert.equal(state.eye.position.y, 1.68);
  } finally {
    state.navigation.dispose();
  }
});
