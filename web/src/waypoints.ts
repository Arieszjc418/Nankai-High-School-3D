import type { Vector3 } from 'three';
import type { CameraSpec } from './schema.d.ts';

export type Waypoint = {
  name: string;
  view: CameraSpec;
  inside: boolean;
  links: Waypoint[];
};

// The surveyed frame and bearing live in the model, not in a second map.
// Room links are visitor shortcuts, not claims about doors or circulation.
type Stop = [view: string, name: string];
const places: [Stop, ...Stop[]][] = [
  [['stone', '校训石']],
  [['xiangyu-porch', '翔宇楼门廊'], ['hall', '翔宇楼中厅']],
  [['hall-doors', '瑞廷礼堂东门']],
  [['boling-portal', '伯苓楼正门'], ['museum', '校史馆']],
  [['fansun-columns', '范孙楼柱廊']],
  [['clock', '情系南开钟碑']],
  [['xizhai-lane', '西斋']],
  [['north-exit', '北院南门']],
  [['bridge-under', '二纬路桥下']],
  [['chuanjian-west', '传鉴楼操场侧通道']],
  [['chuanjian-colonnade', '传鉴楼南廊']],
  [['complex-arcade', '综合楼拱廊']],
];

export function waypoints(views: ReadonlyMap<string, CameraSpec>) {
  const stops: Waypoint[] = [];
  for (const [[id, name], ...rooms] of places) {
    const view = views.get(id);
    if (!view) continue;
    const entry: Waypoint = { view, name, inside: false, links: [] };
    stops.push(entry);
    for (const [room, title] of rooms) {
      const interior = views.get(room);
      if (!interior) continue;
      const destination = { name: title, view: interior, inside: true, links: [entry] };
      entry.links.push(destination);
      stops.push(destination);
    }
  }
  return stops;
}

/** Match height as well as plan position: a lecture room can be above a museum. */
export function nearby(stops: Waypoint[], eye: Vector3) {
  let nearest: Waypoint | undefined;
  let best = 4.8 ** 2;
  for (const stop of stops) {
    if (!stop.links.length) continue;
    const [x, y, z] = stop.view.position;
    if (Math.abs(eye.y - y) > 1.25) continue;
    const d = (x - eye.x) ** 2 + (z - eye.z) ** 2;
    if (d < best) { nearest = stop; best = d; }
  }
  return nearest;
}
