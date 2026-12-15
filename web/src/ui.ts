import { credit } from './compare.ts';
import { CampusMap } from './map.ts';
import { movement } from './state.ts';
import { heading } from './views.ts';
import type { CampusManifest, Media } from './schema.d.ts';
import type { Viewer } from './viewer.ts';

const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const panels: Record<string, string> = { places: '地点索引', routes: '漫游路线', map: '双院地图', options: '显示与操作', evidence: '资料与范围' };
const modes = { orbit: '环绕视角', walk: '步行视角', tour: '路线漫游', compare: '实拍对照' };
const statuses = { complete: '已建', partial: '部分', blocked: '缺证' };
const zones = { north: '北院', south: '南院', link: '连接区' };
const legacy: Record<string, string> = { stills: 'gallery', film: 'gallery' };
const row = (parent: HTMLElement, name: string, action: () => void, reason?: string | null) => {
  const button = document.createElement('button');
  button.textContent = name;
  if (reason) {
    button.disabled = true;
    const explanation = document.createElement('small');
    explanation.textContent = reason;
    button.append(explanation);
  } else button.onclick = action;
  parent.append(button);
  return button;
};

export function bindUI(viewer: Viewer, manifest: CampusManifest, image: (item: Media) => string) {
  const { state, comparison, canvas, studio, metrics } = viewer;
  const views = new Map(manifest.views.map(view => [view.id, view]));
  const renders = manifest.media.filter(item => item.kind === 'render');
  const album = byId<HTMLDialogElement>('album');
  const progress = byId<HTMLInputElement>('seek');
  const filter = byId<HTMLInputElement>('filter');
  const status = byId('status');
  const north = byId('north');
  const sheet = byId('sheet');
  const chrome = byId('chrome');
  const cameraButtons = document.querySelectorAll<HTMLButtonElement>('#zones button');
  const panelButtons = document.querySelectorAll<HTMLButtonElement>('[data-panel]');
  const map = new CampusMap(manifest, assetId => {
    const view = manifest.views.find(v => v.asset_id === assetId && v.id !== 'compare');
    const asset = manifest.assets.find(a => a.id === assetId);
    if (view) go(view.id);
    else message(`${asset?.name ?? assetId}：${asset?.missing.join('、') || '尚无独立机位'}`);
  });
  let panel = '', page = 0, timer = 0;
  let resumeAfterAlbum = false;

  function message(text: string) {
    window.clearTimeout(timer);
    status.textContent = text;
    status.hidden = false;
    timer = window.setTimeout(() => { status.hidden = true; }, 5000);
  }

  function showPanel(name = '') {
    if (panel) byId(panel).hidden = true;
    panel = name;
    sheet.hidden = !name;
    if (name) {
      state.keys.clear();
      byId('panel-title').textContent = panels[name];
      byId(name).hidden = false;
      if (name === 'places') { filter.value = ''; filterRows(); }
      if (name === 'options') showMetrics();
      if (name === 'map') updateMap();
    }
    for (const button of panelButtons) button.setAttribute('aria-expanded', String(button.dataset.panel === panel));
  }

  function clean(hide: boolean) {
    showPanel();
    chrome.hidden = hide;
    byId('restore').hidden = !hide;
    document.body.classList.toggle('clean', hide);
    viewer.resize();
  }

  function synchronize() {
    const { mode, view, route } = state;
    document.body.dataset.mode = mode;
    document.body.dataset.view = mode === 'compare' ? comparison.view!.id : view.id;
    byId('mode').textContent = modes[mode];
    byId('view-title').textContent = route?.name ?? view.name;
    byId('walk-label').textContent = mode === 'walk' ? '环绕' : mode === 'tour' ? '接管' : '步行';
    byId('walk').setAttribute('aria-pressed', String(mode === 'walk'));
    byId('lighting').hidden = !studio.cinematic;
    byId('light').querySelector('span')!.textContent = state.cinematic ? '电影 · 非历史实景' : '中性日景';
    byId('fast').querySelector('span')!.textContent = studio.fast ? '开' : '关';
    byId('pad').hidden = mode !== 'walk';
    byId('player').hidden = mode !== 'tour';
    byId('comparison').hidden = mode !== 'compare';
    byId('hint').textContent = mode === 'orbit' ? '拖动环绕　滚轮缩放　双击聚焦' : mode === 'walk' ? '拖动转向　WASD 移动　Shift 加速' : '空格暂停　方向键接管';
    for (const button of document.querySelectorAll<HTMLButtonElement>('[data-view]')) {
      button.setAttribute('aria-current', String(button.dataset.view === view.id));
    }
  }

  const updateMap = () => map.follow(state.focus, heading(state.camera), state.route ?? undefined);

  function showMetrics() {
    const ms = metrics.routeFrames ? `${(metrics.routeMs / metrics.routeFrames).toFixed(1)} ms / 帧` : '尚未播放';
    const output = byId('metrics');
    output.textContent = `${metrics.calls} 次绘制 · ${metrics.triangles} 三角面\n模型纹理估算 ${(metrics.textureBytes / 1048576).toFixed(1)} MiB\n首帧提交 ${metrics.startupMs} ms\n路线 ${ms}`;
    output.dataset.measurements = JSON.stringify(metrics);
  }

  function markUrl(id: string) {
    if (location.hash !== `#${id}`) history.replaceState(null, '', `#${id}`);
  }

  function leaveCompare() {
    comparison.exit(state);
    markUrl(state.view.id);
    viewer.changed();
    viewer.resize();
  }

  function unavailable(id: string) {
    const reason = Object.hasOwn(manifest.unavailable, id) && manifest.unavailable[id];
    message(reason || '该机位缺少足够的实景依据，暂未开放。');
  }

  function go(raw: string) {
    const id = views.has(raw) || Object.hasOwn(manifest.unavailable, raw) ? raw : Object.hasOwn(legacy, raw) ? legacy[raw] : raw;
    const isPhoto = id === 'compare' || comparison.items.has(id);
    if (state.comparison && !isPhoto) leaveCompare();
    if (id === 'gallery') { openAlbum(); return; }
    if (isPhoto) {
      if (chrome.hidden) clean(false);
      if (!comparison.enter(state, image, id)) { unavailable(id); return; }
      status.hidden = true;
      showPanel();
      markUrl(id);
      viewer.changed();
      viewer.resize();
      return;
    }
    const view = views.get(id);
    if (!view) { unavailable(id); return; }
    status.hidden = true;
    showPanel();
    markUrl(id);
    viewer.select(view);
  }

  function toggleWalk() {
    if (panel !== 'map') showPanel();
    if (state.mode === 'walk') state.orbit();
    else if (!state.walk()) { message('附近没有经核实且可安全站立的地面，步行暂未开放。'); return; }
    viewer.changed();
  }

  function pause() {
    if (state.progress === 1) state.seek(0);
    state.playing = !state.playing;
    viewer.changed();
  }

  function light() {
    state.cinematic = !state.cinematic;
    viewer.changed();
  }

  function layout() { go(state.view.id === 'layout' ? 'garden' : 'layout'); }

  function showPrint(index: number) {
    page = (index + renders.length) % renders.length;
    const item = renders[page];
    byId('caption').textContent = item.title;
    byId('folio').textContent = `${page + 1} / ${renders.length}`;
    const print = byId<HTMLImageElement>('print');
    print.alt = item.title;
    print.src = image(item);
    credit(byId('print-credit'), item);
  }

  function openAlbum() {
    if (!renders.length) { unavailable('stills'); return; }
    showPanel();
    state.keys.clear();
    resumeAfterAlbum = state.playing;
    state.playing = false;
    const index = renders.findIndex(item => item.view_id === state.view.id);
    showPrint(index >= 0 ? index : 0);
    album.showModal();
  }

  function filterRows() {
    const query = filter.value.trim().toLocaleLowerCase();
    for (const result of byId('view-list').querySelectorAll('button')) {
      result.hidden = !result.textContent.toLocaleLowerCase().includes(query) && !result.dataset.view?.includes(query);
    }
  }

  for (const view of manifest.views) {
    const item = row(byId('view-list'), view.name, () => go(view.id));
    item.dataset.view = view.id;
  }
  for (const [id, reason] of Object.entries(manifest.unavailable)) {
    const item = row(byId('view-list'), `#${id}`, () => unavailable(id), reason);
    item.dataset.view = id;
  }
  for (const [route, reason] of state.routes) {
    const item = row(byId('route-list'), route.name, () => {
      if (state.tour(route)) { showPanel(); viewer.changed(); }
    }, reason);
    item.dataset.route = route.id;
  }
  for (const asset of manifest.assets) {
    const details = document.createElement('details');
    const title = document.createElement('summary');
    title.textContent = `${zones[asset.campus]} · ${asset.name}`;
    const flag = document.createElement('span');
    const interpreted = asset.claim_ids.some(id => id.includes('-geometry-fx-'));
    flag.textContent = interpreted ? '含推定' : statuses[asset.status];
    title.prepend(flag);
    const info = document.createElement('small');
    info.textContent = `可见对象 ${asset.count}。${asset.missing.length ? `未核实：${asset.missing.join('、')}。` : ''}${interpreted ? '编号含 fx- 的部分参考旧版推定。' : ''}记录：${asset.claim_ids.join('、') || '暂无'}。`;
    details.append(title, info);
    byId('coverage').append(details);
  }
  byId('notice').textContent = manifest.notice;
  byId('geography').textContent = `仅限天津市南开区南开四马路 22 号本部南北两院。${manifest.frame.crs}，以${manifest.frame.origin}为相对原点。地图与影像配准存在误差，不作测绘或现场通行依据。`;
  byId('attribution').textContent = byId('map-credit').textContent = manifest.attribution;
  filter.oninput = filterRows;
  for (const button of cameraButtons) button.onclick = () => go(button.dataset.view!);
  for (const button of panelButtons) button.onclick = () => showPanel(panel === button.dataset.panel ? '' : button.dataset.panel);
  byId('home').onclick = () => go('campus');
  byId('close').onclick = () => showPanel();
  byId('hide').onclick = byId('clean').onclick = () => clean(true);
  byId('restore').onclick = () => clean(false);
  byId('zoom-in').onclick = () => viewer.zoom(0.78);
  byId('zoom-out').onclick = () => viewer.zoom(1 / 0.78);
  byId('layout').onclick = layout;
  byId('capture').onclick = byId('save').onclick = () => viewer.capture();
  byId('light').onclick = light;
  byId('fast').onclick = () => { studio.fast = !studio.fast; viewer.resize(); viewer.changed(); };
  byId('compare').onclick = () => go('compare');
  const photoIds = [...comparison.items.keys()];
  byId('next-photo').hidden = photoIds.length < 2;
  byId('next-photo').onclick = () => go(photoIds[(photoIds.indexOf(comparison.view!.id) + 1) % photoIds.length]);
  byId('exit-compare').onclick = leaveCompare;
  byId('walk').onclick = byId('takeover').onclick = toggleWalk;
  byId('pause').onclick = pause;
  byId('stop').onclick = () => { state.orbit(); viewer.changed(); };
  progress.oninput = () => { state.playing = false; state.seek(progress.valueAsNumber / 10000); viewer.request(); };
  byId('gallery').onclick = openAlbum;
  byId('prev').onclick = () => showPrint(page - 1);
  byId('next').onclick = () => showPrint(page + 1);
  byId('visit').onclick = () => { resumeAfterAlbum = false; album.close(); go(renders[page].view_id); };
  byId('close-gallery').onclick = () => album.close();
  album.onclose = () => { if (resumeAfterAlbum && state.route) { state.playing = true; viewer.changed(); } };

  viewer.addEventListener('change', synchronize);
  viewer.addEventListener('captureerror', () => message('未能保存截图'));
  viewer.addEventListener('draw', () => {
    if (state.mode !== 'compare') north.style.transform = `rotate(${-heading(state.camera)}deg)`;
    if (panel === 'map') updateMap();
    if (panel === 'options') showMetrics();
    if (state.mode === 'tour') {
      progress.valueAsNumber = Math.round(state.progress * 10000);
      byId('percent').textContent = `${Math.round(state.progress * 100)}%`;
      byId('pause').textContent = state.playing ? '暂停' : state.progress === 1 ? '重播' : '继续';
    }
  });

  let drag: PointerEvent | null = null;
  canvas.onpointerdown = e => {
    if (panel) showPanel();
    if (state.mode === 'tour') toggleWalk();
    if (state.mode !== 'walk' || drag) return;
    canvas.setPointerCapture(e.pointerId);
    drag = e;
  };
  canvas.onpointermove = e => {
    if (!drag || drag.pointerId !== e.pointerId || state.mode !== 'walk') return;
    const rotation = state.eye.rotation;
    rotation.y -= (e.clientX - drag.clientX) * 0.005;
    rotation.x = Math.max(-1.48, Math.min(1.48, rotation.x - (e.clientY - drag.clientY) * 0.005));
    drag = e;
    viewer.request();
  };
  canvas.onlostpointercapture = e => { if (drag?.pointerId === e.pointerId) drag = null; };
  canvas.ondblclick = e => viewer.focus(e.clientX, e.clientY);
  function pressKey(key: string) {
    if (state.keys.has(key)) return;
    state.keys.add(key);
    // A brief tap can finish before the next animation frame. Give it one simulation tick.
    if (key !== 'shift') state.step(1 / 60);
    viewer.request();
  }
  for (const key of document.querySelectorAll<HTMLButtonElement>('#pad button')) {
    key.onpointerdown = e => {
      key.setPointerCapture(e.pointerId);
      pressKey(key.dataset.key!);
    };
    key.onlostpointercapture = () => state.keys.delete(key.dataset.key!);
  }

  window.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
    const key = e.key.toLowerCase();
    if (album.open) {
      if (key === 'arrowleft') showPrint(page - 1);
      if (key === 'arrowright') showPrint(page + 1);
      if (key === 'g' && !e.repeat) album.close();
      return;
    }
    if (key === 'escape') {
      if (state.comparison) leaveCompare();
      else if (panel) showPanel();
      else if (chrome.hidden) clean(false);
      else go('campus');
      return;
    }
    if (state.comparison) { if (key === 'b' && !e.repeat) leaveCompare(); return; }
    const target = e.target;
    if (target instanceof HTMLElement && (target.isContentEditable || target.matches('textarea,select,input:not([type=range])'))) return;
    if (target instanceof HTMLInputElement && key.startsWith('arrow')) return;
    if (state.mode === 'tour' && key === ' ') {
      e.preventDefault();
      if (!e.repeat) pause();
      return;
    }
    if (movement.includes(key) || key === 'shift') {
      if (state.mode === 'tour' && key !== 'shift') toggleWalk();
      if (state.mode === 'walk') {
        e.preventDefault();
        pressKey(key);
      }
      return;
    }
    if (e.repeat) return;
    if (key === 'h') clean(!chrome.hidden);
    else if (key === 'm') { if (chrome.hidden) clean(false); showPanel(panel === 'map' ? '' : 'map'); }
    else if (key === 'f') toggleWalk();
    else if (key === 'g') openAlbum();
    else if (key === 'b') go('compare');
    else if (key === 'l') light();
    else if (key === 'c') layout();
    else if (/^[1-7]$/.test(key)) go(key === '1' ? 'xiangyu' : `xiangyu-${key}`);
  });
  window.addEventListener('keyup', e => state.keys.delete(e.key.toLowerCase()));
  window.addEventListener('blur', () => { state.keys.clear(); drag = null; });
  const navigate = () => go(location.hash.slice(1) || 'campus');
  window.addEventListener('hashchange', navigate);
  chrome.hidden = false;
  status.hidden = true;
  synchronize();
  if (location.hash) navigate();
}
