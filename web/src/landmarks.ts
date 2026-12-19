import { OrthographicCamera, Vector3 } from 'three';
import type { CameraSpec } from './schema.d.ts';
import type { Viewer } from './viewer.ts';

// Read the anchor from the authored camera target (E, H, -N), never from
// screen coordinates. Order is the priority when the projection gets crowded.
const destinations = [
  ['xiangyu', '翔宇楼'], ['track', '风雨操场'], ['bridge', '二纬路天桥'],
  ['ruiting', '瑞廷礼堂'], ['chuanjian', '传鉴楼'], ['gate', '北院东门'], ['complex', '综合楼'],
  ['boling', '伯苓楼'], ['fansun', '范孙楼'], ['xizhai', '西斋'], ['clock', '情系南开钟碑'],
  ['gym', '综合体育馆'], ['stand', '西看台'], ['southgate', '南院正门'], ['courts', '南院球场'],
] as const;

export function bindLandmarks(viewer: Viewer, views: ReadonlyMap<string, CameraSpec>, go: (id: string) => void) {
  const layer = document.getElementById('landmarks')!;
  const toggle = document.getElementById('toggle-landmarks')!;
  const ruler = document.getElementById('ruler')!;
  const distance = document.getElementById('distance')!;
  const controls = ['origin', 'scene-tools', 'legend', 'dock', 'scale', 'ruler', 'disclosure'].map(id => document.getElementById(id)!);
  const pins: { button: HTMLButtonElement; view: CameraSpec; x: number; y: number; width: number; height: number }[] = [];
  for (const [id, title] of destinations) {
    const view = views.get(id);
    if (!view?.asset_id) continue;
    const button = document.createElement('button');
    button.dataset.landmark = id;
    const marker = document.createElement('i');
    marker.setAttribute('aria-hidden', 'true');
    button.append(marker, title);
    button.onclick = () => go(id);
    layer.append(button);
    pins.push({ button, view, x: 0, y: 0, width: 0, height: 0 });
  }
  const point = new Vector3();
  const occupied: { left: number; top: number; right: number; bottom: number }[] = [];
  let enabled = true;
  toggle.onclick = () => {
    enabled = !enabled;
    toggle.setAttribute('aria-pressed', String(enabled));
    layer.hidden = !enabled;
    if (enabled) viewer.request();
  };

  function update() {
    const { camera } = viewer.state;
    const overview = viewer.overview && camera instanceof OrthographicCamera;
    ruler.hidden = toggle.hidden = !overview;
    layer.hidden = !overview || !enabled;
  }

  viewer.addEventListener('draw', () => {
    const { camera, view } = viewer.state;
    if (ruler.hidden || !(camera instanceof OrthographicCamera) || document.body.classList.contains('clean') || viewer.stage.parentElement!.inert) return;
    const bounds = viewer.frame.getBoundingClientRect();
    const pixels = bounds.width * camera.zoom / (camera.right - camera.left);
    // Horizontal spans on an unrolled orthographic camera have no foreshortening.
    const limit = Math.min(140, Math.max(120, bounds.width * .26)) / pixels;
    const unit = 10 ** Math.floor(Math.log10(limit));
    const meters = unit * (limit >= 5 * unit ? 5 : limit >= 2 * unit ? 2 : 1);
    const text = `${Number(meters.toPrecision(2))} m`;
    if (text !== distance.textContent) distance.textContent = text;
    ruler.style.width = `${meters * pixels}px`;
    if (!enabled) return;

    const compact = bounds.width < 620 || bounds.height < 380;
    const zone = view.id === 'layout' ? 'north' : view.id;
    const regional = zone === 'north' || zone === 'south';
    const stem = compact ? 17 : 30;
    layer.style.setProperty('--stem', `${stem}px`);
    occupied.length = 0;
    for (const control of controls) occupied.push(control.getBoundingClientRect());
    // Batch layout reads before positioning the callouts. Invisible buttons
    // retain their measurements but are neither hit targets nor tab stops.
    for (const pin of pins) {
      pin.width = pin.button.offsetWidth;
      pin.height = pin.button.offsetHeight;
    }
    let count = 0;
    for (const pin of pins) {
      const { button, view: destination, width, height } = pin;
      let visible = false;
      if (count < (compact ? 4 : 7) && (!regional || destination.asset_id!.startsWith(zone + '-'))) {
        point.fromArray(destination.target).project(camera);
        const x = Math.round((1 + point.x) * bounds.width / 2);
        const y = Math.round((1 - point.y) * bounds.height / 2);
        const left = bounds.left + x - width / 2, right = left + width;
        if (Math.abs(point.z) <= 1 && left > bounds.left + 6 && right < bounds.right - 6) {
          // Try the opposite side before dropping a label near the title or another pin.
          let below = point.y < -.18;
          for (let attempt = 0; attempt < 2; attempt++, below = !below) {
            const top = bounds.top + y - (below ? 0 : height + stem);
            const bottom = top + height + stem;
            if (top <= bounds.top + 6 || bottom >= bounds.bottom - 6 || occupied.some(box =>
              left < box.right + 12 && right > box.left - 12 && top < box.bottom + 10 && bottom > box.top - 10)) continue;
            occupied.push({ left, right, top, bottom });
            count++;
            visible = true;
            button.classList.toggle('below', below);
            const offset = y + (below ? stem : -stem - height);
            if (pin.x !== x || pin.y !== offset) {
              pin.x = x; pin.y = offset;
              button.style.transform = `translate(${x}px,${offset}px) translateX(-50%)`;
            }
            break;
          }
        }
      }
      button.style.visibility = visible ? 'visible' : 'hidden';
    }
  });
  return update;
}
