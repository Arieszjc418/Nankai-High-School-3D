import { byId, choice, icon, label, zones } from './dom.ts';
import type { CameraSpec, CampusManifest, Route, Summary } from './schema.d.ts';

const subjects: [string, RegExp][] = [
  ['室内', /校史镜|中厅|课堂|教室|馆内|楼座|礼堂内|展柜|休息厅|观众厅|室内|门厅/],
  ['连廊', /廊|天桥|骑河|过道|雨篷|楼梯|步道|bridge-|arcade-|xizhai-(?:link|lane)/],
  ['浮雕', /浮雕|卷草|铭|石雕|柱头|柱础|台基|纹|八芒|校徽|匾|题字|卷叶|雕像|铜像|槽|檐|影壁|石刻|boling-|xiangyu-(?:flutes|stone)|relief|thunder/],
  ['树荫', /梧桐|林荫|林苑|桃李|草坪|绿地|花园|花坛|藤|树冠|庭院|grove|plaza|garden/],
  ['围墙', /wall-|翼墙|栅|老校门|横巷|看台背|铁门|校门|二十二号|三十六号/],
];

export function catalogue(manifest: CampusManifest, assets: Map<string, Summary>, go: (id: string) => void) {
  const list = byId('view-list');
  const filter = byId<HTMLInputElement>('filter');
  const topics = byId('topics');
  const siblings = new Map<string, number>();
  let topic = '', building = '';
  function indexView(id: string, title: string, assetId?: string | null, reason?: string) {
    const asset = assetId ? assets.get(assetId) : undefined;
    const text = [id, title, reason].join(' ');
    const tags = subjects.filter(([name, pattern]) => pattern.test(text) ||
      (name === '室内' && asset?.kind === 'interior')).map(([name]) => name);
    const aliases = assetId === 'north-boling' || assetId === 'north-museum' ? '校史馆 伯苓楼' : '';
    const region = asset ? zones[asset.campus] : '';
    const button = choice(list, () => go(id), label(region || (reason ? '缺证' : '总览'), 'small'), label(title));
    if (reason) {
      button.disabled = true;
      button.append(label(reason, 'small'));
    } else {
      button.append(icon('visit-icon'));
      if (assetId) siblings.set(assetId, 1 + (siblings.get(assetId) ?? 0));
    }
    button.dataset.view = id;
    const keywords = [text, assetId, asset?.name, region, aliases, ...tags].join(' ').toLowerCase();
    return { button, tags, keywords, assetId };
  }
  const results = manifest.views.map(view => indexView(view.id, view.name, view.asset_id));
  for (const [id, reason] of Object.entries(manifest.unavailable)) results.push(indexView(id, '#' + id, null, reason));
  const related = choice(topics, () => { topic = 'related'; update(); });
  const tabs = ['', ...subjects.map(([name]) => name)].map(name => {
    const button = choice(topics, () => { topic = name; update(); }, name || '全部');
    return { button, name };
  });
  function update() {
    const words = filter.value.trim().toLowerCase().split(/\s+/);
    for (const { button, name } of tabs) button.setAttribute('aria-pressed', String(topic === name));
    related.setAttribute('aria-pressed', String(topic === 'related'));
    let count = 0;
    for (const { button, keywords, tags, assetId } of results) {
      const match = topic === 'related' ? assetId === building : !topic || tags.includes(topic);
      button.hidden = !match || !words.every(word => keywords.includes(word));
      if (!button.hidden) count++;
    }
    byId('no-views').hidden = !!count;
    byId('count').textContent = `${count} 处`;
    list.scrollTop = 0;
  }
  filter.oninput = update;
  byId('clear-search').onclick = () => { filter.value = topic = ''; update(); filter.focus(); };
  byId('places').onkeydown = event => {
    if (event.isComposing) return;
    const field = event.target === filter;
    if (!field && !list.contains(event.target as Node)) return;
    if (!['ArrowDown', 'ArrowUp', 'Enter'].includes(event.key)) return;
    const rows = list.querySelectorAll<HTMLButtonElement>('button:not([hidden]):enabled');
    if (!rows.length) return;
    if (event.key === 'Enter') {
      if (field) { event.preventDefault(); rows[0].click(); }
      return;
    }
    event.preventDefault();
    const i = Array.prototype.indexOf.call(rows, event.target);
    const next = event.key === 'ArrowDown' ? i + 1 : field ? rows.length - 1 : i - 1;
    (rows[next] ?? filter).focus();
  };
  return {
    count: (id: string) => siblings.get(id) ?? 0,
    open(view: CameraSpec, scope: boolean) {
      building = scope ? view.asset_id ?? '' : '';
      related.hidden = !building;
      related.textContent = assets.get(building)?.name.split(' · ')[0] ?? '';
      topic = building ? 'related' : '';
      topics.scrollLeft = 0;
      filter.value = '';
      for (const { button } of results) button.setAttribute('aria-current', String(button.dataset.view === view.id));
      update();
      if (!document.body.classList.contains('touch')) filter.focus({ preventScroll: true });
    },
  };
}

export function itineraries(routes: Map<Route, string | null>, preview: (route: Route) => void, play: (route: Route) => void) {
  const buttons = new Map<Route, HTMLButtonElement>();
  function highlight(route: Route) {
    for (const [item, button] of buttons) button.setAttribute('aria-current', String(item === route));
    preview(route);
  }
  for (const [route, reason] of routes) {
    const title = label(route.name);
    const row = choice(byId('route-list'), () => {
      if (row.getAttribute('aria-current') === 'true') play(route);
      else highlight(route);
    }, title);
    buttons.set(route, row);
    row.dataset.route = route.id;
    if (reason) {
      row.disabled = true;
      title.append(label(reason, 'small'));
      continue;
    }
    let length = 0;
    for (let i = 1; i < route.points.length; i++) {
      const [x, y, z] = route.points[i - 1], [u, v, w] = route.points[i];
      length += Math.hypot(x - u, y - v, z - w);
    }
    title.append(label(`${Math.round(length)} m`, 'small'));
    row.append(label('出发', 'b'), icon('start-icon'));
    // Touch has no hover: preview on the first tap, play on the second.
    row.onpointerenter = event => { if (event.pointerType === 'mouse') highlight(route); };
    row.onfocus = () => { if (!document.body.classList.contains('touch') || row.matches(':focus-visible')) highlight(route); };
  }
  return () => {
    for (const [item, button] of buttons) {
      if (!button.disabled) { highlight(item); break; }
    }
  };
}

export function evidence(manifest: CampusManifest) {
  const statuses = { complete: '已建', partial: '部分', blocked: '缺证' };
  byId('notice').textContent = manifest.notice;
  byId('geography').textContent = `北院在南开四马路 22 号，南院在 36 号。图上坐标以${manifest.frame.origin}为原点（${manifest.frame.crs}），仅供在模型中定位。`;
  byId('attribution').textContent = manifest.attribution;
  for (const asset of manifest.assets) {
    const details = document.createElement('details');
    const interpreted = asset.claim_ids.some(id => id.includes('-geometry-fx-'));
    const title = label(`${zones[asset.campus]} · ${asset.name}`, 'summary');
    title.prepend(label(interpreted ? '含推定' : statuses[asset.status]));
    const note = interpreted ? '编号含 fx- 的细部依据照片和旧版模型补建。' : '';
    let limits = asset.missing.length ? '待核实：' : '';
    for (const entry of asset.missing) limits += /[。！？]$/.test(entry) ? entry : `${entry}。`;
    details.append(title, label(`${asset.count} 个构件。${note}${limits}`, 'small'));
    if (asset.claim_ids.length) {
      const records = document.createElement('details');
      records.append(label('查看依据编号', 'summary'), label(asset.claim_ids.join('、'), 'small'));
      details.append(records);
    }
    byId('coverage').append(details);
  }
}
