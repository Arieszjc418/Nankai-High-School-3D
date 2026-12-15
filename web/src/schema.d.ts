// Generated from manifest.schema.json by node tools/schema.mjs.

export interface CampusManifest {
  assets: Summary[];
  attribution: string;
  frame: Frame;
  map: MapFeature[];
  media: Media[];
  navigation: Navigation;
  notice: string;
  routes: Route[];
  schema_version: 1;
  unavailable: Unavailable;
  views: CameraSpec[];
}
export interface Summary {
  campus: 'north' | 'south' | 'link';
  claim_ids: string[];
  count: number;
  id: string;
  kind: string;
  missing: string[];
  name: string;
  status: 'complete' | 'partial' | 'blocked';
}
export interface Frame {
  blender: 'E,N,H';
  crs: 'EPSG:32650';
  gltf: 'E,H,-N';
  origin: string;
  /**
   * @minItems 2
   * @maxItems 2
   */
  origin_lonlat: [number, number];
  unit: 'm';
}
export interface MapFeature {
  asset_id: string;
  kind: 'polygon' | 'path' | 'point';
  rings: [number, number][][];
}
export interface Media {
  attribution: string;
  file: string;
  id: string;
  kind: 'reference' | 'render';
  title: string;
  url: string | null;
  view_id: string;
}
export interface Navigation {
  surfaces: Surface[];
}
export interface Surface {
  asset_id: string;
  component_id: string;
  indices: number[];
  positions: number[];
  role: 'collision' | 'walkable';
}
export interface Route {
  id: string;
  name: string;
  points: [number, number, number][];
  reason: string | null;
}
export interface Unavailable {
  [k: string]: string;
}
export interface CameraSpec {
  asset_id?: string | null;
  height: number;
  id: string;
  intrinsics?: [[number, number, number], [number, number, number], [number, number, number]] | null;
  name: string;
  ortho_scale?: number | null;
  photo_id?: string | null;
  /**
   * @minItems 3
   * @maxItems 3
   */
  position: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  rotation: [[number, number, number], [number, number, number], [number, number, number]];
  /**
   * @minItems 3
   * @maxItems 3
   */
  target: [number, number, number];
  width: number;
}
