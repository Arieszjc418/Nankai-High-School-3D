import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { BoxGeometry, Mesh, Vector3 } from 'three';
import { Gates } from '../src/gates.ts';
import { WalkGeometry } from '../src/walk-geometry.ts';
import { Navigation } from '../src/navigation.ts';
import type { CampusManifest, Route, Surface } from '../src/schema.d.ts';

type Point = Route['points'][number];

function floor(x0: number, x1: number, y0 = 0, y1 = y0, z0 = -2, z1 = 2): Surface {
  return {
    asset_id: 'road', component_id: 'floor', role: 'walkable',
    positions: [x0, y0, z0, x1, y1, z0, x1, y1, z1, x0, y0, z1],
    indices: [0, 2, 1, 0, 3, 2],
  };
}

function wall(x: number, z0: number, z1: number): Surface {
  return {
    asset_id: 'gate', component_id: 'wall', role: 'collision',
    positions: [x, 0, z0, x, 2.1, z0, x, 2.1, z1, x, 0, z1],
    indices: [0, 1, 2, 0, 2, 3],
  };
}

function route(id: string, ...points: Point[]): Route {
  return { id, name: id, points, reason: null };
}

function manifest(surfaces: Surface[], routes: Route[] = []): CampusManifest {
  return {
    schema_version: 1, assets: [], attribution: '', notice: '', map: [], media: [], unavailable: {},
    frame: { blender: 'E,N,H', crs: 'EPSG:32650', gltf: 'E,H,-N', origin: 'gate', origin_lonlat: [0, 0], unit: 'm' },
    views: [{ id: 'gate', name: '入口', asset_id: 'gate', position: [1, 5, 0], target: [0, 0, 0],
      height: 600, width: 800, rotation: [[1, 0, 0], [0, 1, 0], [0, 0, 1]] }],
    navigation: { surfaces }, routes,
  };
}

function near(actual: number, expected: number) {
  assert.ok(Math.abs(actual - expected) < 1e-6, `${actual} ≠ ${expected}`);
}

test('walk and tour climb both ramps in both directions, independently of the road below', () => {
  const nav = new Navigation(manifest([
    floor(-2, 0), floor(0, 6, 0, 3), floor(6, 10, 3), floor(10, 16, 3, 0), floor(16, 18),
    floor(7, 9, 0, 0, -5, 5),
  ]));
  const points: Point[] = [[-1, 0, 0], [0, 0, 0], [6, 3, 0], [10, 3, 0], [16, 0, 0], [17, 0, 0]];
  for (const dir of [1, -1]) {
    const cross = route('bridge', ...(dir > 0 ? points : points.toReversed()));
    assert.equal(nav.testRoute(cross), null);
    const foot = nav.sample(cross, 0, new Vector3());
    const velocity = new Vector3(6 * dir, 0, 0);
    for (let i = 1; i <= 180; i++) {
      nav.move(foot, velocity, 1 / 60);
      const x = dir === 1 ? -1 + i / 10 : 17 - i / 10;
      near(foot.x, x);
      near(foot.y, Math.max(0, Math.min(x / 2, 3, (16 - x) / 2)));
      assert.ok(nav.supported(nav.sample(cross, i / 180, new Vector3())));
    }
  }
  const below = route('road', [8, 0, -4], [8, 0, 4]);
  assert.equal(nav.testRoute(below), null);
  const foot = new Vector3(8, 0, -4);
  for (let i = 0; i < 10; i++) nav.move(foot, new Vector3(0, 0, 8), 0.1);
  near(foot.z, 4);
  near(foot.y, 0);
  assert.ok(!nav.supported(new Vector3(8, 1, 0)));
  assert.match(nav.testRoute(route('jump', [8, 0, 0], [8, 3, 0]))!, /标高|地面/);
});

test('one-sided walls stop approaches from both sides, allow sliding and respect a real opening', () => {
  const nav = new Navigation(manifest([floor(-3, 3), wall(0, -2, -0.4), wall(0, 0.4, 2)]));
  for (const dir of [1, -1]) {
    const foot = new Vector3(-dir * 0.6, 0, 1);
    nav.move(foot, new Vector3(dir * 9, 0, 0), 30);
    assert.ok(foot.x * dir <= -0.25 && foot.x * dir > -0.41);
    nav.move(foot, new Vector3(dir * 4, 0, 3), 0.1);
    near(foot.z, 1.3);
    assert.ok(foot.x * dir <= -0.25);
    assert.match(nav.testRoute(route('wall', [-dir, 0, 1], [dir, 0, 1]))!, /障碍/);
    foot.set(-dir * 0.4, 0, 0);
    nav.move(foot, new Vector3(dir * 9, 0, 0), 0.1);
    near(foot.x, dir * 0.5);
  }
  assert.equal(nav.testRoute(route('gate', [-1, 0, 0], [1, 0, 0])), null);
  assert.match(nav.testRoute(route('shoulder', [-1, 0, 0.2], [1, 0, 0.2]))!, /障碍/);
});

test('a low deck blocks both modes beneath it without blocking its own upper surface', () => {
  const nav = new Navigation(manifest([floor(-3, 3), floor(-1, 1, 1.8)]));
  const foot = new Vector3(-1.5, 0, 0);
  nav.move(foot, new Vector3(9, 0, 0), 0.1);
  assert.ok(foot.x < -1);
  assert.match(nav.testRoute(route('under', [-2, 0, 0], [2, 0, 0]))!, /净空/);
  assert.equal(nav.testRoute(route('over', [-1, 1.8, 0], [1, 1.8, 0])), null);
});

test('an independently rounded ramp and landing meet at slow and fast stride lengths', () => {
  const nav = new Navigation(manifest([floor(-1, 0, 0, .4), floor(.000002, 1, .4)]));
  for (const speed of [1, 8]) {
    const foot = new Vector3(-.005, .398, 0);
    nav.move(foot, new Vector3(speed, 0, 0), 1 / 60);
    near(foot.x, speed / 60 - .005);
    near(foot.y, .4);
  }
});

test('no airborne shortcuts over narrow gaps, even on a resumed frame', () => {
  const nav = new Navigation(manifest([floor(-2, 0.02), floor(0.03, 2)]));
  const foot = new Vector3(-0.4, 0, 0);
  nav.move(foot, new Vector3(9, 0, 0), 10);
  assert.ok(foot.x <= 0.02 && foot.x > -0.15);
  assert.match(nav.testRoute(route('gap', [-0.4, 0, 0], [0.5, 0, 0]))!, /连续/);
  assert.ok(!nav.supported(new Vector3(0.025, 0, 0)));
});

test('step limit applies uphill and downhill; valid steps sample on the surface, not in air', () => {
  for (const h of [0.22, 0.23]) {
    const nav = new Navigation(manifest([floor(-1, 0), floor(0, 1, h)]));
    for (const dir of [1, -1]) {
      const path = dir > 0 ? route('up', [-0.45, 0, 0], [0.45, h, 0]) : route('down', [0.45, h, 0], [-0.45, 0, 0]);
      const foot = new Vector3().fromArray(path.points[0]);
      nav.move(foot, new Vector3(9 * dir, 0, 0), 0.1);
      if (h === 0.22) {
        assert.equal(nav.testRoute(path), null);
        near(foot.x, dir * 0.45);
        near(foot.y, path.points[1][1]);
        assert.ok(nav.supported(nav.sample(path, 0.75, new Vector3())));
      } else {
        assert.ok(nav.testRoute(path));
        assert.ok(foot.x * dir <= 0);
      }
    }
  }
});

test('resumed time and diagonal speed are bounded without mutating the input velocity', () => {
  const nav = new Navigation(manifest([floor(-5, 5)]));
  const foot = new Vector3(), velocity = new Vector3(90, 27, 90);
  nav.move(foot, velocity, 20);
  near(foot.length(), 1.28);
  near(foot.x, foot.z);
  near(foot.y, 0);
  assert.deepEqual(velocity.toArray(), [90, 27, 90]);
  nav.move(foot, new Vector3(0, 0, -4.4), 1 / 120);
  near(foot.x - foot.z, 4.4 / 120);
});

test('sampling follows arc length through sharp turns and duplicate waypoints', () => {
  const nav = new Navigation(manifest([floor(-5, 5), wall(0, 0, 2)]));
  const path = route('corner', [-1, 0, 1], [-1, 0, 1], [-1, 0, -1], [3, 0, -1]);
  assert.equal(nav.testRoute(path), null);
  const out = new Vector3();
  assert.equal(nav.sample(path, 1 / 3, out), out);
  assert.deepEqual(out.toArray(), [-1, 0, -1]);
  assert.deepEqual(nav.sample(path, 0.5, out).toArray(), [0, 0, -1]);
  assert.deepEqual(nav.sample(path, -1, out).toArray(), path.points[0]);
  assert.deepEqual(nav.sample(path, 2, out).toArray(), path.points.at(-1));
});

test('spawn uses real surfaces, rejects the interior of a closed pillar and releases collision state', () => {
  const pillar: Surface = {
    asset_id: 'gate', component_id: 'pier', role: 'collision',
    positions: [-1, 0, -1, 1, 0, -1, 1, 0, 1, -1, 0, 1, -1, 3, -1, 1, 3, -1, 1, 3, 1, -1, 3, 1],
    indices: [0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6, 0, 4, 5, 0, 5, 1, 1, 5, 6, 1, 6, 2,
      2, 6, 7, 2, 7, 3, 3, 7, 4, 3, 4, 0],
  };
  const nav = new Navigation(manifest([floor(-2, 2), pillar]));
  assert.ok(!nav.supported(new Vector3()));
  const point = nav.spawn('gate');
  assert.ok(point && nav.supported(point));
  assert.ok(Math.max(Math.abs(point.x), Math.abs(point.z)) >= 1.25);
  const approach = new Vector3(1.7, 0, 0);
  nav.move(approach, new Vector3(-9, 0, 0), 0.1);
  assert.ok(approach.x >= 1.25 && approach.x < 1.4);
  nav.dispose();
  assert.equal(nav.spawn('gate'), null);
  assert.ok(!nav.supported(point));
  const empty = new Navigation(manifest([pillar]));
  assert.equal(empty.spawn('gate'), null);
  assert.ok(empty.testRoute(route('missing', [0, 0, 0], [1, 0, 0])));
});

test('a view inside an open arcade starts on the photographed spot even outside the survey polygon', () => {
  const nav = new Navigation(manifest([floor(-2, 2), wall(16, -2, 2)]));
  const paving = new Mesh(new BoxGeometry(21, .16, 3));
  paving.position.set(16, .06, 0);
  const pier = new Mesh(new BoxGeometry(.4, 3, 1));
  pier.position.set(18, 1.5, 0);
  for (const mesh of [paving, pier]) mesh.updateMatrixWorld();
  const world = new WalkGeometry([paving, pier], new Gates([], []));
  const spot = nav.fromEye(new Vector3(16, 1.7, 0), world);
  assert.ok(spot);
  near(spot.y, .14);
  near(spot.x, 16);
  assert.equal(nav.fromEye(new Vector3(17.76, 1.7, 0), world), null);
  assert.equal(nav.fromEye(new Vector3(16, 40, 0), world), null);
  nav.dispose();
});

test('free walking crosses proxy walls and missing paving both ways, but stops at a rendered wall', () => {
  const data = manifest([floor(-1, 1), wall(0, -2, 2)]);
  const nav = new Navigation(data);
  const facade = new Mesh(new BoxGeometry(.1, 3, 3));
  facade.position.set(4, 1.5, 0);
  const hidden = facade.clone();
  hidden.visible = false;
  hidden.position.x = 2;
  for (const mesh of [facade, hidden]) mesh.updateMatrixWorld();
  const world = new WalkGeometry([facade, hidden], new Gates([], []));
  const foot = new Vector3(-.6, 0, 0), velocity = new Vector3(6, 0, 0);
  for (let i = 0; i < 10; i++) nav.move(foot, velocity, .1, world);
  assert.ok(foot.x > 3.5 && foot.x <= 3.71);
  assert.equal(foot.y, 0);
  velocity.negate();
  for (let i = 0; i < 7; i++) nav.move(foot, velocity, .1, world);
  assert.ok(foot.x < -.35 && nav.supported(foot));
  assert.match(nav.testRoute(route('proxy', [-.6, 0, 0], [.6, 0, 0]))!, /障碍/);
  assert.match(nav.testRoute(route('gap', [.6, 0, 0], [2, 0, 0]))!, /地面/);
  nav.dispose();
});

test('free walking traverses the bridge in both directions and stays at grade beneath the deck', () => {
  const nav = new Navigation(manifest([
    floor(0, 6, 0, 3), floor(6, 10, 3), floor(10, 16, 3, 0),
  ]));
  const deck = new Mesh(new BoxGeometry(4, .2, 4));
  deck.position.set(8, 2.9, 0);
  deck.updateMatrixWorld();
  const world = new WalkGeometry([deck], new Gates([], []));
  const foot = new Vector3(-1, 0, 0), velocity = new Vector3(6, 0, 0);
  for (const dir of [1, -1]) {
    velocity.x = 6 * dir;
    for (let i = 0; i < 180; i++) {
      nav.move(foot, velocity, 1 / 60, world);
      near(foot.y, Math.max(0, Math.min(foot.x / 2, 3, (16 - foot.x) / 2)));
    }
    near(foot.x, dir === 1 ? 17 : -1);
  }
  foot.set(8, 0, -5);
  velocity.set(0, 0, 5);
  for (let i = 0; i < 20; i++) {
    nav.move(foot, velocity, .1, world);
    near(foot.y, 0);
  }
  near(foot.z, 5);
  nav.dispose();
});

test('route CLI reports the same traversal outcomes and keeps evidence exclusions intact', t => {
  const dir = mkdtempSync(join(tmpdir(), 'campus-routes-'));
  t.after(() => rmSync(dir, { recursive: true }));
  const file = join(dir, 'manifest.json');
  const data = manifest([floor(-2, 2), wall(0, -2, 2)], [
    route('north', [-1, 0, -1], [-1, 0, 1]),
    route('south', [-1, 0, 0], [1, 0, 0]),
    { ...route('bridge'), reason: '缺少桥面标高证据' },
    route('court', [1, 0, 1], [1, 0, 1]),
  ]);
  writeFileSync(file, JSON.stringify(data));
  const tool = fileURLToPath(new URL('../tools/routes.mjs', import.meta.url));
  const result = JSON.parse(execFileSync(process.execPath, [tool, file], { encoding: 'utf8' }));
  assert.equal(result.north, null);
  assert.match(result.south, /障碍/);
  assert.equal(result.bridge, '缺少桥面标高证据');
  assert.match(result.court, /路线点/);
});
