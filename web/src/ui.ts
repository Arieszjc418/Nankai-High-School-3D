import { catalogue, evidence, itineraries } from './catalogue.ts';
import { gallery } from './collection.ts';
import type { Collection } from './collection.ts';
import { byId, choice, icon, label, zones } from './dom.ts';
import { image } from './loader.ts';
import { bindLandmarks } from './landmarks.ts';
import { CampusMap } from './map.ts';
import { bindWalkInput } from './walk-input.ts';
import { heading } from './views.ts';
import { nearby, waypoints } from './waypoints.ts';
import type { Waypoint } from './waypoints.ts';
import type { CampusManifest } from './schema.d.ts';
import type { Viewer } from './viewer.ts';

const pages = {
  chapters: '目录', places: '找地点', map: '校园地图', routes: '路线',
  travel: '传送', options: '设置', evidence: '资料来源',
} as const;
type Page = keyof typeof pages;
const movement: Record<string, string> = {
  KeyW: 'w', KeyA: 'a', KeyS: 's', KeyD: 'd', ShiftLeft: 'shift', ShiftRight: 'shift',
  ArrowUp: 'arrowup', ArrowLeft: 'arrowleft', ArrowDown: 'arrowdown', ArrowRight: 'arrowright',
};
const markUrl = (id: string) => {
  const hash = id ? `#${id}` : '';
  if (location.hash !== hash) history.replaceState(null, '', location.href.split('#')[0] + hash);
};

export function bindUI(viewer: Viewer, manifest: CampusManifest, edition: Collection) {
  const { state, comparison, canvas, studio, metrics } = viewer;
  const views = new Map(manifest.views.map(view => [view.id, view]));
  const assets = new Map(manifest.assets.map(asset => [asset.id, asset]));
  const sheet = byId<HTMLDialogElement>('sheet');
  const status = byId('status');
  const chrome = byId('chrome');
  const orbitLabel = canvas.getAttribute('aria-label')!;
  const progress = byId<HTMLInputElement>('seek');
  const pointer = bindWalkInput(viewer, pauseWalk);
  const stops = waypoints(views);
  const enter = byId('enter');
  const landmarks = bindLandmarks(viewer, views, go);
  const search = catalogue(manifest, assets, go);
  const panelButtons = document.querySelectorAll<HTMLButtonElement>('button[data-panel]');
  const map = new CampusMap(manifest, stops, assetId => {
    const asset = assets.get(assetId);
    if (state.mode === 'walk' && asset?.status !== 'blocked') {
      const stop = (assetId === 'south-courts' && stops.find(p => p.view.id === 'ping-pong'))
        || stops.find(p => asset?.kind !== 'path' && p.view.asset_id === assetId);
      if (stop) return jump(stop);
      message('这里没有传送点，请选附近的建筑。');
      return;
    }
    const view = manifest.views.find(v => v.asset_id === assetId && !comparison.items.has(v.id));
    if (view) return go(view.id);
    message(`${asset?.name ?? assetId}：${asset?.missing.join('、') || '暂无单独视角'}`);
  });
  const updateMap = () => map.follow(state.focus, heading(state.camera), state.route ?? undefined);
  const previewRoutes = itineraries(state.routes, route => map.trace(route, true), route => {
    if (!state.tour(route)) return;
    hideSheet();
    edition.hide();
    markUrl(state.view.id);
    viewer.changed();
    canvas.focus({ preventScroll: true });
  });
  let paused = false;
  let door: Waypoint | undefined;
  let lastOverview = 'campus', timer = 0;
  let beforeCompare: Element | null = null;
  let returnToCover = false, resumeAfterAlbum = false;
  let page: Page | undefined;
  const trail: Page[] = [];
  const album = gallery(edition.prints, id => { resumeAfterAlbum = false; go(id); }, () => {
    if (resumeAfterAlbum && state.route) { state.playing = true; viewer.changed(); }
    resumeAfterAlbum = false;
  });

  function message(text: string) {
    window.clearTimeout(timer);
    const output = sheet.open ? byId('panel-note') : status;
    output.textContent = text;
    output.hidden = false;
    timer = window.setTimeout(() => { output.hidden = true; }, 5000);
  }

  function walkChrome() {
    const walking = state.mode === 'walk';
    document.body.classList.toggle('immersive', walking && !paused && !page);
    byId('walk-tools').hidden = !walking || paused || !!page;
    byId('walk-menu').hidden = !walking || !paused || !!page;
  }
  function pauseWalk() {
    if (state.mode !== 'walk') return;
    paused = true;
    pointer.release();
    walkChrome();
    if (!page && !chrome.hidden) byId('resume').focus({ preventScroll: true });
  }
  function resumeWalk() {
    paused = false;
    hideSheet();
    walkChrome();
    canvas.focus({ preventScroll: true });
    pointer.lock();
    viewer.request();
  }
  function jump(stop: Waypoint) {
    if (!viewer.teleport(stop.view)) return message(`${stop.name}附近没有可站立的地面。`);
    pointer.reset();
    status.hidden = true;
    markUrl(stop.view.id);
    resumeWalk();
  }
  function travelOptions(local?: Waypoint) {
    const list = byId('landings');
    list.replaceChildren();
    function section(title: string, points: Waypoint[]) {
      if (!points.length) return;
      const group = document.createElement('div');
      list.append(label(title, 'h2'), group);
      for (const stop of points) {
        const button = choice(group, () => jump(stop), icon(stop.inside ? 'door' : 'pin'), stop.name);
        button.dataset.stop = stop.view.id;
        button.setAttribute('aria-current', String(state.view.id === stop.view.id));
      }
    }
    if (local) section(local.name, local.links);
    else for (const campus of ['north', 'link', 'south'] as const) {
      section(zones[campus], stops.filter(stop => assets.get(stop.view.asset_id!)?.campus === campus));
    }
  }
  function useDoor() {
    const stop = nearby(stops, state.eye.position);
    if (!stop) return;
    if (stop.links.length === 1) jump(stop.links[0]);
    else showPage('travel', { local: stop });
  }

  // A single modal owns focus. Nested journeys (e.g. directory > map >
  // search) go back one page on Escape; choosing a destination ends the stack.
  function hideSheet() {
    if (!page) return;
    byId(page).hidden = true;
    page = undefined;
    trail.length = 0;
    sheet.close();
    walkChrome();
    for (const button of panelButtons) button.setAttribute('aria-expanded', 'false');
  }
  function closeSheet() {
    hideSheet();
    if (state.mode === 'walk' && !paused) resumeWalk();
  }
  function up() {
    const parent = trail.pop();
    if (parent) showPage(parent, { returning: true });
    else closeSheet();
  }
  function showPage(name: Page, options: { local?: Waypoint; returning?: boolean; related?: boolean } = {}) {
    const { local, returning, related } = options;
    if (chrome.hidden) clean(false);
    if (page) {
      byId(page).hidden = true;
      if (!returning && name !== page) trail.push(page);
    }
    page = name;
    pointer.release();
    walkChrome();
    const walking = state.mode === 'walk';
    sheet.dataset.section = name;
    byId('parent').hidden = !trail.length;
    byId('panel-note').hidden = true;
    byId('panel-title').textContent = local ? '选择入口' : pages[name];
    byId('atlas-page').hidden = name !== 'map' && name !== 'routes';
    byId('drawing').inert = name === 'routes';
    byId(name).hidden = false;
    byId(name).scrollTop = 0;
    if (name === 'chapters') {
      byId('to-cover').hidden = !edition.available || edition.active;
    } else if (name === 'map') {
      byId('districts').hidden = walking;
      byId('map-help').textContent = walking ? '箭头标出你的位置。点建筑传送。' : '点建筑查看。虚线范围待核实。';
      byId('from-map').querySelector('span')!.textContent = walking ? '选传送点' : '找地点';
      updateMap();
    } else if (name === 'routes') previewRoutes();
    else if (name === 'travel') travelOptions(local);
    else if (name === 'options') {
      byId('save').hidden = byId('clean').hidden = edition.active;
      showMetrics();
    } else if (name === 'evidence' && !byId('coverage').childElementCount) evidence(manifest);
    if (!sheet.open) sheet.showModal();
    byId('close').focus({ preventScroll: true });
    if (name === 'places') search.open(state.view, !!related);
    for (const button of panelButtons) button.setAttribute('aria-expanded', String(button.dataset.panel === name));
  }
  function togglePage(name: Page) {
    if (page === name) closeSheet();
    else showPage(name);
  }
  function clean(hide: boolean) {
    pointer.release();
    hideSheet();
    chrome.hidden = hide;
    byId('restore').hidden = !hide;
    document.body.classList.toggle('clean', hide);
    walkChrome();
    viewer.request();
  }

  function synchronize() {
    const { mode, view, route } = state;
    document.body.dataset.mode = mode;
    document.body.dataset.view = mode === 'compare' ? comparison.view!.id : view.id;
    if (viewer.overview) lastOverview = view.id;
    document.body.classList.toggle('overview', viewer.overview);
    byId('orbit-tools').hidden = mode !== 'orbit';
    byId('player').hidden = mode !== 'tour';
    byId('comparison').hidden = mode !== 'compare';
    byId('zones').hidden = !viewer.overview;
    byId('context').hidden = viewer.overview;
    byId('back').querySelector('span')!.textContent = lastOverview === 'north' ? '返回北院' : lastOverview === 'south' ? '返回南院' : '返回全景';
    const siblings = view.asset_id ? search.count(view.asset_id) : 0;
    byId('related').hidden = siblings < 2;
    byId('view-title').textContent = view.name;
    byId('walk-place').textContent = view.name;
    if (route) byId('tour-title').textContent = route.name;
    landmarks();
    byId('lighting').hidden = !studio.cinematic;
    byId('light').querySelector('span')!.textContent = state.cinematic ? '模拟夕照' : '日光';
    byId('fast').setAttribute('aria-checked', String(studio.fast));
    if (mode !== 'walk') { paused = false; pointer.release(); }
    walkChrome();
    canvas.setAttribute('aria-label', mode === 'walk' ? '步行，WASD 移动，鼠标环视，E 进出，T 传送，M 地图，Esc 菜单' : orbitLabel);
    canvas.inert = mode === 'compare';
    const zone = view.id === 'layout' ? 'north' : view.id === 'south' || view.id === 'north' ? view.id : 'campus';
    for (const item of document.querySelectorAll<HTMLButtonElement>('#zones button')) item.setAttribute('aria-current', String(item.dataset.view === zone));
  }
  function showMetrics() {
    const ms = metrics.routeFrames ? `${(metrics.routeMs / metrics.routeFrames).toFixed(1)} ms / 帧` : '尚未播放';
    const output = byId('metrics');
    output.textContent = `${metrics.calls} 次绘制 · ${metrics.triangles} 三角面\n模型纹理估算 ${(metrics.textureBytes / 1048576).toFixed(1)} MiB\n首帧提交 ${metrics.startupMs} ms\n路线 ${ms}`;
    output.dataset.measurements = JSON.stringify(metrics);
  }

  function leaveCompare() {
    comparison.exit(state);
    markUrl(returnToCover ? '' : state.view.id);
    viewer.changed();
    viewer.resize();
    if (returnToCover) edition.show();
    if (state.mode === 'walk') pauseWalk();
    else if (beforeCompare instanceof HTMLElement) beforeCompare.focus({ preventScroll: true });
    beforeCompare = null;
  }
  function unavailable(id: string) {
    const reason = Object.hasOwn(manifest.unavailable, id) && manifest.unavailable[id];
    message(reason || '暂无这个视角。');
  }
  function showCover() {
    hideSheet();
    if (state.mode !== 'orbit') { state.orbit(); viewer.changed(); }
    markUrl('');
    edition.show();
    byId('begin').focus({ preventScroll: true });
  }
  function go(id: string) {
    const photo = id === 'compare' || comparison.items.has(id);
    if (state.comparison && !photo) leaveCompare();
    if (id === 'gallery' || id === 'stills' || id === 'film') return openAlbum();
    if (chrome.hidden) clean(false);
    if (photo) {
      const switching = !!state.comparison;
      if (!comparison.enter(state, image, id)) return unavailable(id);
      hideSheet();
      if (!switching) {
        returnToCover = edition.active;
        beforeCompare = document.activeElement;
      }
      edition.hide();
      markUrl(id);
      viewer.changed();
      viewer.resize();
      comparison.slider.focus({ preventScroll: true });
      status.hidden = true;
      return;
    }
    const view = views.get(id);
    if (!view) return unavailable(id);
    status.hidden = true;
    hideSheet();
    edition.hide();
    markUrl(id);
    viewer.select(view);
    canvas.focus({ preventScroll: true });
  }
  function toggleWalk() {
    const start = edition.active ? edition.id :
      viewer.overview && !state.modified && state.view.id !== 'south' ? 'gate' : null;
    if (start) go(start);
    if (page !== 'map') hideSheet();
    if (state.mode === 'walk') {
      state.orbit();
      viewer.changed();
      canvas.focus({ preventScroll: true });
      return;
    }
    if (!state.walk()) return message('附近没有可站立的地面，请换个地点。');
    const entry = start && stops.find(p => !p.inside && p.view.asset_id === state.view.asset_id);
    if (entry && viewer.teleport(entry.view)) markUrl(entry.view.id);
    else viewer.changed();
    if (!page) resumeWalk();
  }
  function pause() {
    if (state.progress === 1) state.seek(0);
    state.playing = !state.playing;
    viewer.changed();
  }
  function light() { state.cinematic = !state.cinematic; viewer.changed(); }
  function layout() { go(state.view.id === 'layout' ? 'garden' : 'layout'); }
  function openAlbum() {
    if (!edition.prints.length) return unavailable('stills');
    hideSheet();
    pauseWalk();
    resumeAfterAlbum = state.playing;
    state.playing = false;
    album.open(edition.active ? edition.id : state.view.id);
  }
  function screen() {
    const enabled = !!document.fullscreenElement;
    for (const button of document.querySelectorAll<HTMLButtonElement>('.screen')) {
      button.hidden = !document.fullscreenEnabled;
      button.title = enabled ? '退出全屏' : '全屏';
      button.setAttribute('aria-label', button.title);
      button.querySelector('use')!.setAttribute('href', enabled ? '#shrink' : '#expand');
      const text = button.querySelector('span');
      if (text) text.textContent = button.title;
      button.onclick = () => (enabled ? document.exitFullscreen() : document.documentElement.requestFullscreen())
        .catch(() => message('此浏览器暂不支持全屏。'));
    }
  }
  screen();
  document.addEventListener('fullscreenchange', screen);
  for (const item of document.querySelectorAll<HTMLButtonElement>('button[data-view]:not(#view-list button)')) {
    item.onclick = () => go(item.dataset.view!);
  }
  for (const button of panelButtons) {
    button.setAttribute('aria-haspopup', 'dialog');
    button.onclick = () => togglePage(button.dataset.panel as Page);
  }
  byId('explore').onclick = () => go(edition.id);
  byId('frontispiece').hidden = !edition.available;
  byId('frontispiece').onclick = byId('to-cover').onclick = showCover;
  byId('related').onclick = () => showPage('places', { related: true });
  byId('from-map').onclick = () => showPage(state.mode === 'walk' ? 'travel' : 'places');
  byId('back').onclick = () => go(lastOverview);
  byId('reset-view').onclick = () => go(state.view.id);
  byId('close').onclick = closeSheet;
  byId('parent').onclick = up;
  sheet.oncancel = event => { event.preventDefault(); up(); };
  sheet.onclick = event => { if (event.target === sheet) closeSheet(); };
  byId('menu').onclick = pauseWalk;
  byId('resume').onclick = resumeWalk;
  enter.onclick = useDoor;
  byId('hide').onclick = byId('clean').onclick = () => clean(true);
  byId('restore').onclick = () => clean(false);
  byId('zoom-in').onclick = () => viewer.zoom(0.78);
  byId('zoom-out').onclick = () => viewer.zoom(1 / 0.78);
  byId('layout').onclick = layout;
  byId('capture').onclick = byId('save').onclick = () => { hideSheet(); viewer.capture(); };
  byId('light').onclick = light;
  byId('fast').onclick = () => { studio.fast = !studio.fast; viewer.resize(); viewer.changed(); };
  byId('compare').onclick = () => go('compare');
  const photoIds = [...comparison.items.keys()];
  byId('next-photo').hidden = photoIds.length < 2;
  byId('next-photo').onclick = () => go(photoIds[(photoIds.indexOf(comparison.view!.id) + 1) % photoIds.length]);
  byId('exit-compare').onclick = leaveCompare;
  for (const id of ['walk', 'begin', 'takeover', 'leave-walk']) byId(id).onclick = toggleWalk;
  byId('pause').onclick = pause;
  byId('stop').onclick = () => { state.orbit(); viewer.changed(); };
  progress.oninput = () => { state.playing = false; state.seek(progress.valueAsNumber / 10000); viewer.request(); };
  byId('gallery').onclick = byId('print-link').onclick = openAlbum;

  const north = document.querySelector<SVGGElement>('#north')!;
  const playLabel = byId('pause').querySelector('span')!;
  const playIcon = byId('pause').querySelector('use')!;
  viewer.addEventListener('change', synchronize);
  viewer.addEventListener('captureerror', () => message('未能保存截图'));
  viewer.addEventListener('draw', () => {
    const degrees = heading(state.camera);
    if (state.mode === 'orbit') north.style.transform = `rotate(${-degrees}deg)`;
    if (state.mode === 'walk') {
      map.track(state.foot, degrees);
      const point = nearby(stops, state.eye.position);
      if (point !== door) {
        door = point;
        enter.hidden = !point;
        if (point) enter.querySelector('span')!.textContent = point.inside ? `返回${point.links[0].name}`
          : point.links.length === 1 ? `进入${point.links[0].name}` : `进入${point.name}`;
      }
    }
    if (page === 'map') updateMap();
    if (page === 'options') showMetrics();
    if (state.mode === 'tour') {
      progress.valueAsNumber = Math.round(state.progress * 10000);
      progress.style.setProperty('--percent', `${state.progress * 100}%`);
      const percent = `${Math.round(state.progress * 100)}%`;
      if (byId('percent').textContent !== percent) byId('percent').textContent = percent;
      const action = state.playing ? '暂停' : state.progress === 1 ? '重播' : '继续';
      if (playLabel.textContent !== action) {
        playLabel.textContent = action;
        playIcon.setAttribute('href', state.playing ? '#pause-icon' : '#start-icon');
      }
    }
  });
  canvas.onpointerdown = e => {
    if (state.mode === 'tour') toggleWalk();
    if (state.mode === 'walk') {
      if (paused) { paused = false; walkChrome(); }
      pointer.start(e);
    }
  };
  canvas.ondblclick = e => viewer.focus(e.clientX, e.clientY);
  window.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || album.active) return;
    const key = e.key.toLowerCase();
    const target = e.target;
    const editable = target instanceof HTMLElement && (target.isContentEditable || target.matches('textarea,select,input:not([type=range])'));
    if (e.isComposing) return;
    if (key === 'escape') {
      e.preventDefault();
      if (e.repeat) return;
      if (page) {
        if (state.mode === 'walk' && !paused && !trail.length) { hideSheet(); pauseWalk(); }
        else up();
      } else if (state.comparison) leaveCompare();
      else if (chrome.hidden) clean(false);
      else if (state.mode === 'walk') {
        if (paused && document.pointerLockElement !== canvas) toggleWalk();
        else pauseWalk();
      } else if (state.mode === 'tour') { state.orbit(); viewer.changed(); }
      else if (!edition.active) {
        if (state.view.id !== 'campus') go('campus');
        else if (edition.available) showCover();
      }
      return;
    }
    if (editable) return;
    if (state.comparison) { if (key === 'b' && !e.repeat) leaveCompare(); return; }
    const direction = movement[e.code];
    if (direction && (!page && !paused || page === 'map') && !edition.active) {
      if (target instanceof HTMLInputElement && e.code.startsWith('Arrow')) return;
      if (e.repeat) return;
      if (state.mode === 'tour' && direction !== 'shift') toggleWalk();
      if (state.mode === 'walk') {
        e.preventDefault();
        if (e.shiftKey) state.keys.add('shift');
        const idle = state.keys.size === Number(state.keys.has('shift')) && !state.stick.lengthSq();
        state.keys.add(direction);
        if (idle && direction !== 'shift') state.step(1 / 60);
        viewer.request();
      }
      return;
    }
    if (page) {
      if (!e.repeat && (page === 'map' && key === 'm' || page === 'travel' && e.code === 'KeyT')) closeSheet();
      return;
    }
    if (state.mode === 'tour' && key === ' ' && !(target instanceof HTMLButtonElement)) {
      e.preventDefault();
      if (!e.repeat) pause();
      return;
    }
    if (e.repeat) return;
    if (key === '/' && !e.shiftKey) { e.preventDefault(); showPage('places'); }
    else if (key === 'h' && !edition.active) clean(!chrome.hidden);
    else if (key === 'm') showPage('map');
    else if (state.mode === 'walk' && e.code === 'KeyT') showPage('travel');
    else if (state.mode === 'walk' && !paused && e.code === 'KeyE') useDoor();
    else if (key === 'f') toggleWalk();
    else if (key === 'g') openAlbum();
    else if (key === 'b') go('compare');
    else if (key === 'l' && !edition.active) light();
    else if (key === 'c') layout();
    else if (/^[1-7]$/.test(key)) go(key === '1' ? 'xiangyu' : `xiangyu-${key}`);
    else if (key === 'enter' && edition.active && target === document.body) go(edition.id);
  });
  window.addEventListener('keyup', e => {
    const key = movement[e.code];
    if (key && !(key === 'shift' && e.shiftKey)) state.keys.delete(key);
  });
  window.addEventListener('hashchange', () => {
    if (album.active) album.close();
    if (location.hash) go(location.hash.slice(1));
    else { if (state.comparison) leaveCompare(); showCover(); }
  });
  chrome.hidden = false;
  viewer.addEventListener('draw', () => {
    if (!timer) status.hidden = true;
    for (const item of edition.cover.querySelectorAll<HTMLElement>('[inert]')) item.inert = false;
  }, { once: true });
  synchronize();
  if (!edition.active) {
    edition.hide();
    if (location.hash) go(location.hash.slice(1));
  }
}
