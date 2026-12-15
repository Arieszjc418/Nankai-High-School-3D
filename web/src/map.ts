import type { Vector3 } from 'three';
import type { CampusManifest } from './schema.d.ts';

function svg<K extends keyof SVGElementTagNameMap>(tag: K, attributes: Record<string, string | number> = {}) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  return node;
}

export class CampusMap {
  readonly marker = svg('g', { class: 'marker' });
  readonly readout = document.querySelector<HTMLElement>('#coordinates')!;
  readonly activeRoute = svg('polyline', { class: 'itinerary' });
  private current = '';

  constructor(manifest: CampusManifest, select: (asset: string) => void) {
    const map = document.querySelector<SVGSVGElement>('#plan')!;
    const assets = new Map(manifest.assets.map(asset => [asset.id, asset]));
    const labels = svg('g', { class: 'labels', 'aria-hidden': 'true' });
    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
    const anchors = [];
    for (const feature of manifest.map) {
      const asset = assets.get(feature.asset_id);
      const name = asset?.name ?? feature.asset_id;
      const group = svg('g', { class: `${feature.kind} ${asset?.campus ?? ''} ${asset?.status ?? ''}`,
        role: 'button', tabindex: '0', 'aria-label': name, 'data-asset': feature.asset_id });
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
      if (d.length) group.append(svg('path', { d: d.join(''), 'fill-rule': 'evenodd' }));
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
    if (!Number.isFinite(left)) return;
    const unit = Math.max(right - left, bottom - top, 1) / 285;
    const pad = 22 * unit;
    map.setAttribute('viewBox', `${left - pad} ${top - pad} ${right - left + 2 * pad} ${bottom - top + 2 * pad}`);
    const placed: { id: string; x: number; z: number; half: number }[] = [];
    labels.setAttribute('font-size', String(10.5 * unit));
    labels.setAttribute('stroke-width', String(3.5 * unit));
    for (const { id, name, x, z } of anchors.sort((a, b) => b.priority - a.priority)) {
      const half = (name.length * 5.4 + 2) * unit;
      if (x - half < left - pad || x + half > right + pad || placed.some(p =>
        p.id === id || (Math.abs(p.z - z) < 15 * unit && Math.abs(p.x - x) < p.half + half))) continue;
      placed.push({ id, x, z, half });
      const text = svg('text', { x, y: z });
      text.textContent = name;
      // Courtyard labels may sit over a hole in the building's polygon.
      text.onclick = () => select(id);
      labels.append(text);
    }
    const arrow = svg('g', { transform: `scale(${unit})` });
    arrow.append(svg('path', { d: 'M0 -12L8 7L0 4L-8 7Z' }));
    this.marker.append(arrow);
    map.append(this.activeRoute, labels, this.marker);
  }

  follow(position: Vector3, degrees: number, route?: CampusManifest['routes'][number]) {
    const { x, z } = position;
    this.marker.setAttribute('transform', `translate(${x} ${z}) rotate(${degrees})`);
    if ((route?.id ?? '') !== this.current) {
      this.current = route?.id ?? '';
      this.activeRoute.setAttribute('points', route?.points.map(([x, , z]) => `${x},${z}`).join(' ') ?? '');
    }
    this.readout.textContent = `E ${x.toFixed(1)}　N ${(-z).toFixed(1)} m`;
  }
}
