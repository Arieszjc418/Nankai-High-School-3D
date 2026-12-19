import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';
import { strict as assert } from 'node:assert';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Vector3 } from 'three';
import { publicManifest } from '../tools/manifest.mjs';
import { Navigation } from '../src/navigation.ts';
import type { CampusManifest } from '../src/schema.d.ts';

const directory = resolve(process.env.CAMPUS_DELIVERY_DIR ?? '../outputs/rebuild/current');
const review = resolve('../.build/reviews/browser');
const url = pathToFileURL(resolve(directory, 'Nankai-Campus.html')).href;
const failures: string[] = [];
let manifest: CampusManifest;

async function screenshot(page: Page, name: string) {
  await page.screenshot({ path: resolve(review, `${name}.png`), animations: 'disabled' });
}

async function diagnostics(page: Page, name: string) {
  await page.locator('#scene-tools [data-panel="chapters"]').click();
  await page.locator('#chapters [data-panel="options"]').click();
  const measurements = await page.locator('#metrics').getAttribute('data-measurements');
  expect(measurements).toBeTruthy();
  const stats = JSON.parse(measurements!);
  await writeFile(resolve(review, `${name}.json`), JSON.stringify(stats, null, 2));
  await page.locator('#close').click();
  return stats;
}

async function expectGateStart(page: Page) {
  await expect(page.locator('body')).toHaveAttribute('data-mode', 'walk');
  await expect(page.locator('#bearing')).toHaveAttribute('transform', /^rotate\(/);
  const [east, south, degrees] = await page.locator('#radar').evaluate(radar => {
    const { e, f } = radar.querySelector<SVGGElement>('g')!.transform.baseVal[0].matrix;
    return [-e, -f, radar.querySelector<SVGGElement>('#bearing')!.transform.baseVal[0].angle];
  });
  const door = manifest.navigation.surfaces.find(s => s.asset_id === 'north-east-gate' && s.component_id === 'stop-main')!;
  const [ax, , az, bx, , bz] = door.positions;
  const dx = (ax + bx) / 2 - east, dz = (az + bz) / 2 - south;
  const angle = degrees * Math.PI / 180;
  // Outside the east gate and looking through its central opening, not away from school.
  expect(dx).toBeLessThan(0);
  expect(Math.hypot(dx, dz)).toBeLessThan(10);
  expect((dx * Math.sin(angle) - dz * Math.cos(angle)) / Math.hypot(dx, dz)).toBeGreaterThan(.98);
}

async function checkView(page: Page, id: string) {
  if (manifest.views.some(view => view.id === id)) {
    await expect(page.locator('body')).toHaveAttribute('data-view', id);
  } else {
    expect(manifest.unavailable[id], `missing explicit reason for ${id}`).toBeTruthy();
    await expect(page.getByRole('status').filter({ hasText: manifest.unavailable[id] })).toBeVisible();
  }
}

test.beforeAll(async () => {
  await mkdir(review, { recursive: true });
  manifest = publicManifest(await readFile(resolve(directory, 'Nankai-Campus.glb')));
});

test.beforeEach(async ({ page }) => {
  failures.length = 0;
  page.on('pageerror', error => failures.push(error.message));
  page.on('console', msg => { if (msg.type() === 'error') failures.push(msg.text()); });
  await page.context().route(/^https?:/i, async route => {
    failures.push(`Network request: ${route.request().url()}`);
    await route.abort();
  });
  await page.goto(url);
  await expect(page.locator('body')).toHaveAttribute('data-ready', 'true', { timeout: 30_000 });
  await checkView(page, 'campus');
  await expect(page.locator('#story-name')).toHaveText('东门');
  await expect.poll(() => page.locator('#panes img.on').evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  if (page.viewportSize()!.width < 600) {
    await screenshot(page, 'mobile-cover');
    await page.locator('#panorama').tap();
  } else await page.locator('#panorama').click();
  await expect(page.locator('#cover')).toBeHidden();
  await expect(page.locator('#campus')).toBeVisible();
});

test.afterEach(() => expect(failures).toEqual([]));

test('offline overview, map, hash navigation, photo restoration, gallery and capture', async ({ page }) => {
  await page.locator('#frontispiece').click();
  await screenshot(page, 'cover');
  await page.locator('#begin').click();
  await expectGateStart(page);
  await page.keyboard.press('f');
  await page.locator('#frontispiece').click();
  await expect(page.locator('#stills [aria-current=true]')).toContainText('北院东门');
  await page.locator('#print-link').click();
  await expect(page.locator('#album')).toBeVisible();
  await page.locator('#visit').click();
  await checkView(page, 'gate');
  await page.locator('#frontispiece').click();
  await page.keyboard.press('ArrowRight');
  await expect(page.locator('#stills [aria-current=true]')).toContainText('翔宇楼');
  await page.locator('#explore').click();
  await checkView(page, 'xiangyu');
  await page.locator('#related').click();
  await expect(page.locator('#view-list [data-view="xiangyu"]')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.keyboard.press('/');
  await expect(page.locator('#filter')).toBeFocused();
  await page.locator('#filter').fill('北院 翔宇');
  await expect(page.locator('#view-list [data-view="xiangyu"]')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.locator('#scene-tools [data-panel="chapters"]').click();
  await page.locator('#chapters [data-panel="map"]').click();
  await page.locator('#from-map').click();
  await page.keyboard.press('Escape');
  await expect(page.locator('#map')).toBeVisible();
  await page.locator('#parent').click();
  await expect(page.locator('#chapters')).toBeVisible();
  await page.locator('#close').click();
  await page.keyboard.press('Escape');
  await checkView(page, 'campus');
  await screenshot(page, 'desktop');
  const pin = page.getByRole('button', { name: '翔宇楼', exact: true });
  const original = (await pin.boundingBox())!;
  await page.locator('#zoom-in').click();
  await expect.poll(async () => (await pin.boundingBox())?.x).not.toBe(original.x);
  await page.locator('#reset-view').click();
  await expect.poll(() => pin.boundingBox()).toEqual(original);
  await page.locator('#toggle-landmarks').click();
  await expect(pin).toBeHidden();
  await page.locator('#zones [data-view="north"]').click();
  await expect(pin).toBeHidden();
  await page.locator('#toggle-landmarks').click();
  await pin.click();
  await checkView(page, 'xiangyu');
  await expect(page.locator('#landmarks')).toBeHidden();
  await page.locator('#back').click();
  await checkView(page, 'north');
  await page.locator('#home').click();
  const stats = await diagnostics(page, 'desktop');
  expect(stats.triangles).toBeGreaterThan(0);
  expect(stats.calls).toBeGreaterThan(0);
  expect(stats.startupMs).toBeGreaterThan(0);
  await page.keyboard.press('m');
  const shapes = page.locator('#plan [data-asset]');
  await expect(shapes).toHaveCount(manifest.map.filter(feature => feature.rings.some(r => r.length)).length);
  await expect(page.locator('#coordinates')).toHaveText(/^E .+N .+ m$/);
  const labels = await page.locator('#plan .labels text').allTextContents();
  expect(new Set(labels).size).toBe(labels.length);
  expect(labels).toEqual(expect.arrayContaining(['翔宇楼', '传鉴楼', '风雨操场']));
  await screenshot(page, 'map');
  await page.locator('#plan [data-asset="north-xiangyu"]').press('Enter');
  await checkView(page, 'xiangyu');
  await expect(page.locator('#plan')).toBeHidden();
  for (const id of ['north', 'south', 'xiangyu', 'stone', 'tele', 'layout', 'garden', 'crosswalk', 'plaza',
    'bridge', 'track', 'stand', 'courts', 'gym', 'arena', 'dining', 'chuanjian', 'complex', 'southgate',
    'grove', 'clock', 'run', 'hall', 'classroom', 'reading', 'side', 'eaves', 'arcade', 'gate']) {
    await page.goto(`${url}#${id}`);
    await checkView(page, id);
  }
  for (const id of ['film', 'stills']) {
    await page.goto(`${url}#${id}`);
    await expect(page.locator('#album')).toBeVisible();
    await page.locator('#close-gallery').click();
  }
  await page.keyboard.press('Escape');
  await page.keyboard.press('1');
  await checkView(page, 'xiangyu');
  await page.keyboard.press('Escape');
  await page.keyboard.press('c');
  await checkView(page, 'layout');
  if (manifest.views.some(view => view.id === 'layout')) {
    await page.keyboard.press('c');
    await checkView(page, 'garden');
  }
  await page.keyboard.press('Escape');
  await checkView(page, 'campus');
  const canvas = page.locator('#campus');
  const baseline = await canvas.screenshot();
  await page.mouse.move(720, 450);
  await page.mouse.down();
  await page.mouse.move(832, 482, { steps: 4 });
  await page.mouse.up();
  await page.mouse.wheel(0, -135);
  await expect.poll(async () => baseline.equals(await canvas.screenshot())).toBe(false);
  await page.keyboard.press('l');
  await expect(page.locator('#lighting')).toBeVisible();
  const before = await canvas.screenshot({ path: resolve(review, 'before-comparison.png') });
  await page.keyboard.press('b');
  const ref = manifest.media.find(media => media.kind === 'reference' && media.view_id === 'compare');
  if (ref) {
    await expect(page.locator('body')).toHaveAttribute('data-mode', 'compare');
    await expect(page.locator('#photograph')).toHaveJSProperty('complete', true);
    const spec = manifest.views.find(view => view.id === 'compare')!;
    await expect(page.locator('#photograph')).toHaveJSProperty('naturalWidth', spec.width);
    await expect(page.locator('#photograph')).toHaveJSProperty('naturalHeight', spec.height);
    await expect(page.locator('#split')).toBeFocused();
    await page.keyboard.press('ArrowRight');
    await expect(page.locator('#split')).toHaveValue('51');
    await screenshot(page, 'compare');
    for (const value of ['100', '0', '50']) {
      await page.locator(`[data-split="${value}"]`).click();
      await expect(page.locator('#split')).toHaveValue(value);
      await expect(page.locator(`[data-split="${value}"]`)).toHaveAttribute('aria-pressed', 'true');
    }
    const other = manifest.media.find(m => m.kind === 'reference' && m.id !== ref.id);
    if (other) {
      await page.locator('#next-photo').click();
      await expect(page.locator('#photograph')).toHaveAttribute('alt', other.title);
      await checkView(page, other.view_id);
      const view = manifest.views.find(v => v.id === other.view_id)!;
      await expect(page.locator('#photograph')).toHaveJSProperty('naturalWidth', view.width);
      await expect(page.locator('#photograph')).toHaveJSProperty('naturalHeight', view.height);
      await screenshot(page, 'compare-second');
    }
    await page.keyboard.press('b');
    await expect(page.locator('body')).toHaveAttribute('data-mode', 'orbit');
    await expect(page.locator('#lighting')).toBeVisible();
    await expect(canvas).toBeFocused();
    await expect.poll(async () => before.equals(await canvas.screenshot({ path: resolve(review, 'after-comparison.png') }))).toBe(true);
  } else {
    await expect(page.locator('#status')).toBeVisible();
  }
  await page.keyboard.press('g');
  const renders = manifest.media.filter(item => item.kind === 'render');
  expect(renders.length).toBeGreaterThan(0);
  await expect(page.getByRole('dialog')).toBeVisible();
  for (let index = 0; index < renders.length; index++) {
    await expect.poll(() => page.locator('#print').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
    await page.keyboard.press('ArrowRight');
  }
  await page.keyboard.press('Escape');
  await page.keyboard.press('h');
  await expect(page.locator('#dock')).toBeHidden();
  await page.keyboard.press('h');
  const [download] = await Promise.all([page.waitForEvent('download'), page.locator('#capture').click()]);
  await download.saveAs(resolve(review, 'capture.png'));
  expect(await download.failure()).toBeNull();
  await page.locator('#home').click();
  await page.locator('#walk').click();
  await expectGateStart(page);
  const lock = () => page.evaluate(() => document.pointerLockElement?.id ?? null);
  await expect.poll(lock).toBe('campus');
  await expect(page.locator('#dock')).toBeHidden();
  await expect(page.locator('#minimap')).toBeInViewport({ ratio: 1 });
  await page.keyboard.press('t');
  await expect.poll(lock).toBeNull();
  const destinations = await page.locator('#landings [data-stop]').evaluateAll(items =>
    items.map(item => (item as HTMLElement).dataset.stop!));
  for (const id of destinations) {
    await page.locator(`[data-stop="${id}"]`).click();
    await checkView(page, id);
    await expect(page.locator('#travel')).toBeHidden();
    await page.keyboard.press('t');
  }
  await page.locator('[data-stop="boling-portal"]').click();
  await checkView(page, 'boling-portal');
  await expect.poll(lock).toBe('campus');
  await expect(page.locator('#enter')).toContainText('校史馆');
  await page.keyboard.press('e');
  await checkView(page, 'museum');
  await page.keyboard.press('e');
  await checkView(page, 'boling-portal');
  await page.keyboard.press('Escape');
  await expect.poll(lock).toBeNull();
  await page.locator('#resume').click();
  await expect.poll(lock).toBe('campus');
  await page.keyboard.press('f');
  await expect.poll(lock).toBeNull();
  await expect(page.locator('#dock')).toBeVisible();
});

test('six itineraries require the same collision and support as free walking', async ({ page }) => {
  const nav = new Navigation(manifest);
  const report = [];
  const point = new Vector3(), next = new Vector3(), velocity = new Vector3();
  const hasCompare = manifest.media.some(item => item.kind === 'reference' && item.view_id === 'compare');
  try {
    for (const id of ['north', 'bridge', 'bridge-back', 'south', 'track', 'court']) {
      const route = manifest.routes.find(route => route.id === id);
      expect(route, `route ${id} should include an explicit disposition`).toBeDefined();
      const reason = nav.testRoute(route!);
      await page.locator('#dock [data-panel="routes"]').click();
      const row = page.locator(`[data-route="${id}"]`);
      await expect(row).toContainText(route!.name);
      if (reason !== null) {
        await expect(row).toBeDisabled();
        await expect(row).toContainText(reason);
        await expect(page.locator('body')).toHaveAttribute('data-mode', 'orbit');
        expect(route!.reason, `declared open but obstructed: ${reason}`).toBeTruthy();
        report.push({ id, blocked: reason });
        await page.locator('#close').click();
        continue;
      }
      // Drive the actual manual movement code through every segment, not just the supplied endpoints.
      point.fromArray(route!.points[0]);
      let samples = 0;
      for (let i = 1; i < route!.points.length; i++) {
        const start = route!.points[i - 1], end = route!.points[i];
        const count = Math.ceil(next.fromArray(end).distanceTo(point) / 0.1);
        for (let j = 1; j <= count; j++) {
          next.set(start[0] + (end[0] - start[0]) * j / count, 0, start[2] + (end[2] - start[2]) * j / count);
          velocity.subVectors(next, point).setY(0).multiplyScalar(60);
          nav.move(point, velocity, 1 / 60);
          assert.ok(Math.hypot(point.x - next.x, point.z - next.z) < 0.002, `${id} stalled on segment ${i}`);
          assert.ok(nav.supported(point), `${id} lost support on segment ${i}`);
          samples++;
        }
        assert.ok(Math.abs(point.y - end[1]) <= 0.002, `${id} reached the wrong elevation on segment ${i}`);
      }
      report.push({ id, manualSamples: samples });
      await row.focus();
      await expect(row).toHaveAttribute('aria-current', 'true');
      await expect(page.locator('#plan .itinerary')).toHaveAttribute('points', /.+/);
      await expect(page.locator('#plan .route-start')).toBeVisible();
      await row.click();
      await expect(page.locator('body')).toHaveAttribute('data-mode', 'tour');
      await expect.poll(async () => Number(await page.locator('#seek').inputValue())).toBeGreaterThan(5);
      await page.keyboard.press('Space');
      await expect(page.locator('#pause')).toHaveText('继续');
      await page.locator('#seek').press('Home');
      await page.locator('#seek').press('PageUp');
      const position = await page.locator('#seek').inputValue();
      expect(Number(position)).toBeGreaterThan(0);
      if (hasCompare) {
        await page.keyboard.press('b');
        await expect(page.locator('#plate')).toBeVisible();
        await page.keyboard.press('Escape');
        await expect(page.locator('body')).toHaveAttribute('data-mode', 'tour');
        await expect(page.locator('#seek')).toHaveValue(position);
        await expect(page.locator('#pause')).toHaveText('继续');
      }
      await page.keyboard.press('m');
      await expect(page.locator('#plan .itinerary')).toHaveAttribute('points', /.+/);
      const marker = page.locator('#plan .marker');
      const start = await marker.getAttribute('transform');
      await page.keyboard.down('w');
      await expect(page.locator('body')).toHaveAttribute('data-mode', 'walk');
      await expect(marker).not.toHaveAttribute('transform', start!);
      await page.keyboard.up('w');
      await page.keyboard.press('Escape');
      await page.keyboard.press('Escape');
    }
    await writeFile(resolve(review, 'routes.json'), JSON.stringify(report, null, 2));
    const stats = await diagnostics(page, 'tour');
    if (report.some(item => item.manualSamples)) expect(stats.routeFrames).toBeGreaterThan(0);
  } finally { nav.dispose(); }
});

test.describe('portrait touchscreen', () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 });
  test('overview, atlas, menu and touch walking with no network', async ({ page }) => {
    await screenshot(page, 'mobile');
    await page.locator('[data-landmark="track"]').tap();
    await checkView(page, 'track');
    await page.locator('#back').tap();
    await checkView(page, 'campus');
    const photo = manifest.media.find(m => m.kind === 'reference' && m.view_id !== 'compare');
    if (photo) {
      await page.goto(`${url}#${photo.view_id}`);
      await checkView(page, photo.view_id);
      await expect(page.locator('#photograph')).toHaveAttribute('alt', photo.title);
      await page.locator('#next-photo').tap();
      await checkView(page, 'compare');
      await screenshot(page, 'mobile-compare');
      await page.locator('#exit-compare').tap();
      await checkView(page, 'campus');
    }
    await page.locator('#dock [data-panel="routes"]').tap();
    const otherRoute = page.locator('#route-list button:enabled[aria-current=false]').first();
    if (await otherRoute.count()) {
      const row = page.locator(`[data-route="${await otherRoute.getAttribute('data-route')}"]`);
      const previous = await page.locator('#plan .itinerary').getAttribute('points');
      await row.tap();
      await expect(page.locator('#plan .itinerary')).not.toHaveAttribute('points', previous!);
      const preview = await page.locator('#plan').getAttribute('viewBox');
      await row.tap();
      await expect(page.locator('#player')).toBeVisible();
      await page.locator('#player [data-panel=map]').tap();
      await expect(page.locator('#plan')).not.toHaveAttribute('viewBox', preview!);
      await page.locator('#close').tap();
      await page.locator('#stop').tap();
    } else await page.locator('#close').tap();
    await page.locator('#dock [data-panel="map"]').tap();
    await expect(page.locator('#plan')).toBeVisible();
    await screenshot(page, 'mobile-map');
    await page.locator('#plan .labels').getByText('翔宇楼', { exact: true }).tap();
    await checkView(page, 'xiangyu');
    await page.locator('#origin [data-panel="places"]').tap();
    await page.locator('#filter').fill('campus');
    await page.locator('#view-list [data-view="campus"]').tap();
    await page.locator('#walk').tap();
    await expectGateStart(page);
    const pad = page.locator('#pad');
    await expect(pad).toBeVisible();
    await expect(page.locator('#dock')).toBeHidden();
    await screenshot(page, 'mobile-walk');
    const map = page.locator('#minimap');
    const coordinates = page.locator('#coordinates');
    await map.tap();
    const start = await coordinates.textContent();
    await expect(page.locator('#player')).toBeHidden();
    await page.locator('#close').tap();
    const session = await page.context().newCDPSession(page);
    const touch = (type: 'touchStart' | 'touchMove' | 'touchEnd', ...touchPoints: { id: number; x: number; y: number }[]) =>
      session.send('Input.dispatchTouchEvent', { type, touchPoints });
    const compass = page.locator('#bearing');
    const orientation = await compass.getAttribute('transform');
    const rect = (await pad.boundingBox())!;
    const left = { id: 1, x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
    const right = { id: 2, x: 280, y: 425 };
    await touch('touchStart', left);
    await touch('touchStart', left, right);
    await touch('touchMove', { ...left, y: left.y - 50 }, { ...right, x: 178, y: 415 });
    await expect(compass).not.toHaveAttribute('transform', orientation!);
    await expect(page.locator('#thumb')).toHaveAttribute('style', /translate/);
    await page.evaluate(() => new Promise<void>(done => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
    await touch('touchEnd');
    await session.detach();
    await expect(pad).not.toHaveClass(/active/);
    await map.tap();
    await expect(coordinates).not.toHaveText(start!);
    await page.locator('#close').tap();
    await page.locator('#menu').tap();
    await page.locator('#leave-walk').tap();
    await expect(page.locator('body')).toHaveAttribute('data-mode', 'orbit');
    await page.locator('#scene-tools [data-panel="chapters"]').tap();
    await page.locator('#gallery').tap();
    await expect(page.locator('#album')).toBeVisible();
    await page.locator('#close-gallery').tap();
    await diagnostics(page, 'mobile');
  });
});
