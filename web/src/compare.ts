import type { CameraSpec, CampusManifest, Media } from './schema.d.ts';
import type { ViewerState } from './state.ts';
import { viewPose } from './views.ts';

export function credit(node: HTMLElement, item: Media) {
  node.textContent = item.attribution;
  if (item.url && /^https?:\/\//i.test(item.url)) {
    const source = document.createElement('a');
    source.href = item.url;
    source.textContent = '查看来源';
    source.target = '_blank';
    source.rel = 'noopener noreferrer';
    node.append(' · ', source);
  }
}

export class Comparison {
  view?: CameraSpec;
  readonly items = new Map<string, Media>();
  readonly element = document.querySelector<HTMLElement>('#plate')!;
  readonly slider = document.querySelector<HTMLInputElement>('#split')!;
  readonly photo = document.querySelector<HTMLImageElement>('#photograph')!;

  private readonly views: CameraSpec[];
  constructor(manifest: CampusManifest) {
    this.views = manifest.views;
    for (const media of manifest.media) if (media.kind === 'reference') this.items.set(media.view_id, media);
    this.slider.oninput = () => this.element.style.setProperty('--split', `${this.slider.value}%`);
  }

  enter(state: ViewerState, image: (item: Media) => string, id: string): boolean {
    const item = this.items.get(id);
    const view = this.views.find(v => v.id === id);
    if (!view || !item) return false;
    this.view = view;
    this.photo.src = image(item);
    this.photo.alt = item.title;
    document.querySelector('#photo-title')!.textContent = view.name;
    credit(document.querySelector('#photo-credit')!, item);
    this.slider.value = '50';
    this.element.style.setProperty('--split', '50%');
    this.element.hidden = false;
    state.keys.clear();
    state.comparison = viewPose(this.view, this.view.width / this.view.height);
    return true;
  }

  exit(state: ViewerState) {
    this.element.hidden = true;
    state.comparison = null;
  }
}
