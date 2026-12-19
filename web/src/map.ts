import type { Vector3 } from 'three';
import type { CampusManifest } from './schema.d.ts';
import type { Waypoint } from './waypoints.ts';

function svg<K extends keyof SVGElementTagNameMap>(tag: K, attributes: Record<string, string | number> = {}) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  return node;
}

export class CampusMap {
  readonly marker = svg('g', { class: 'marker' });
  readonly readout = document.querySelector<HTMLElement>('#coordinates')!;
  readonly activeRoute = svg('polyline', { class: 'itinerary' });
  private readonly start = svg('circle', { class: 'route-start', r: 4 });
  private readonly finish = svg('circle', { class: 'route-finish', r: 4 });
  private readonly plan = document.querySelector<SVGSVGElement>('#plan')!;
  private bounds = '';
  private current = '';
  private previewing = false;
  private readonly vicinity = svg('g');
  private readonly bearing = document.querySelector<SVGGElement>('#bearing')!;
  private east = NaN;
  private south = NaN;
  private angle = NaN;

  constructor(manifest: CampusManifest, stops: Waypoint[], select: (asset: string) => void) {
    const map = this.plan;
    const assets = new Map(manifest.assets.map(asset => [asset.id, asset]));
    const labels = svg('g', { class: 'labels', 'aria-hidden': 'true' });
    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
    const anchors = [];
    for (const [index, feature] of manifest.map.entries()) {
      const asset = assets.get(feature.asset_id);
      const name = asset?.name ?? feature.asset_id;
      const group = svg('g', { class: `${feature.kind} ${asset?.campus ?? ''} ${asset?.status ?? ''}`,
        role: 'button', tabindex: '0', 'aria-label': name, 'data-asset': feature.asset_id, 'data-kind': asset?.kind ?? '' });
      const title = svg('title');
      title.textContent = name;
      group.append(title);
      let x0 = Infinity, z0 = Infinity, x1 = -Infinity, z1 = -Infinity;
      const d = [];
      for (const ring of feature.rings) {
        if (!ring.length) continue;
        for (const [x, z] of ring) {
          x0 = Math.min(x0, x); x1 = Math.max(x1, x);
          z0 = Math.min(z0, z); z1 = Math.max(z1, z);
          if (feature.kind === 'point') group.append(svg('circle', { cx: x, cy: z, r: 2.3 }));
        }
        if (feature.kind !== 'point') d.push(`M${ring.join('L')}${feature.kind === 'polygon' ? 'Z' : ''}`);
      }
      if (!Number.isFinite(x0)) continue;
      if (d.length) {
        const id = `footprint-${index}`;
        group.append(svg('path', { id, d: d.join(''), 'fill-rule': 'evenodd' }));
        // Reference only the shape, not its handlers, tab stops or labels.
        this.vicinity.append(svg('use', { href: `#${id}`, class: asset?.kind ?? feature.kind }));
      }
      left = Math.min(left, x0); top = Math.min(top, z0);
      right = Math.max(right, x1); bottom = Math.max(bottom, z1);
      // A road's bounding box can cover half a campus. Keep the line selectable,
      // but reserve label space for destinations, not road segments or study limits.
      if (asset && asset.status !== 'blocked' && asset.kind !== 'boundary' &&
          (feature.kind !== 'path' || asset.kind === 'bridge')) {
        anchors.push({ id: asset.id, name: name.split(' · ', 1)[0], x: (x0 + x1) / 2, z: (z0 + z1) / 2,
          priority: (x1 - x0) * (z1 - z0) });
      }
      group.onclick = () => select(feature.asset_id);
      group.onkeydown = e => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(feature.asset_id); }
      };
      map.append(group);
    }
    const pins = svg('g', { class: 'pins' });
    for (const stop of stops) {
      if (stop.inside) continue;
      const [x, , z] = stop.view.position;
      const pin = stop.links.length
        ? svg('path', { d: 'M0 -3.6L3.6 0 0 3.6 -3.6 0Z', transform: `translate(${x} ${z})` })
        : svg('circle', { cx: x, cy: z, r: 1.8 });
      pins.append(pin);
    }
    this.vicinity.append(pins);
    document.querySelector('#radar')!.prepend(this.vicinity);
    if (!Number.isFinite(left)) return;
    const unit = Math.max(right - left, bottom - top, 1) / 285;
    const pad = 22 * unit;
    this.bounds = `${left - pad} ${top - pad} ${right - left + 2 * pad} ${bottom - top + 2 * pad}`;
    map.setAttribute('viewBox', this.bounds);
    const placed: { id: string; x: number; z: number; half: number }[] = [];
    labels.setAttribute('font-size', String(8.6 * unit));
    labels.setAttribute('stroke-width', String(2.8 * unit));
    for (const { id, name, x, z } of anchors.sort((a, b) => b.priority - a.priority)) {
      const half = (name.length * 4.45 + 2) * unit;
      if (x - half < left - pad || x + half > right + pad || placed.some(p =>
        p.id === id || (Math.abs(p.z - z) < 13 * unit && Math.abs(p.x - x) < p.half + half))) continue;
      placed.push({ id, x, z, half });
      const text = svg('text', { x, y: z });
      text.textContent = name;
      // Courtyard labels may sit over a hole in the building's polygon.
      text.onclick = () => select(id);
      labels.append(text);
    }
    const arrow = svg('g', { transform: `scale(${.8 * unit})` });
    arrow.append(svg('path', { d: 'M0 -12L8 7L0 4L-8 7Z' }));
    this.marker.append(arrow);
    map.append(labels, this.activeRoute, this.start, this.finish, this.marker);
  }

  track(position: Vector3, degrees: number) {
    if (position.x !== this.east || position.z !== this.south) {
      this.east = position.x;
      this.south = position.z;
      this.vicinity.setAttribute('transform', `translate(${-this.east} ${-this.south})`);
    }
    if (degrees !== this.angle) {
      this.angle = degrees;
      this.bearing.setAttribute('transform', `rotate(${degrees})`);
    }
  }

  trace(route?: CampusManifest['routes'][number], preview = false) {
    if ((route?.id ?? '') === this.current && preview === this.previewing) return;
    this.current = route?.id ?? '';
    this.previewing = preview;
    // Frame short walks as well as the full track. The live map always
    // restores both campuses even when the previewed walk is still active.
    let box = this.bounds;
    if (route && preview) {
      let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
      for (const [x, , z] of route.points) {
        left = Math.min(x, left); right = Math.max(x, right);
        top = Math.min(z, top); bottom = Math.max(z, bottom);
      }
      const pad = Math.max(25, .2 * Math.max(right - left, bottom - top));
      box = `${left - pad} ${top - pad} ${right - left + 2 * pad} ${bottom - top + 2 * pad}`;
    }
    this.plan.setAttribute('viewBox', box);
    this.activeRoute.setAttribute('points', route?.points.map(([x, , z]) => `${x},${z}`).join(' ') ?? '');
    if (route) {
      const first = route.points[0], last = route.points[route.points.length - 1];
      this.start.setAttribute('transform', `translate(${first[0]} ${first[2]})`);
      this.finish.setAttribute('transform', `translate(${last[0]} ${last[2]})`);
    }
  }

  follow(position: Vector3, degrees: number, route?: CampusManifest['routes'][number]) {
    const { x, z } = position;
    this.marker.setAttribute('transform', `translate(${x} ${z}) rotate(${degrees})`);
    this.trace(route);
    this.readout.textContent = `E ${x.toFixed(1)}　N ${(-z).toFixed(1)} m`;
  }
}
