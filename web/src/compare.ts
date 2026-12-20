import type { CameraSpec, CampusManifest, Media } from './schema.d.ts';
import type { ViewerState } from './state.ts';
import { viewPose } from './views.ts';

export function credit(node: HTMLElement, item: Media) {
  function link(url: string, text: string) {
    const a = document.createElement('a');
    a.href = url;
    a.textContent = text;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }
  const license = /(CC BY-SA [\d.]+) (https:\/\/creativecommons\.org\/licenses\/by-sa\/[\d.]+\/)$/.exec(item.attribution);
  node.textContent = license ? item.attribution.slice(0, license.index) : item.attribution;
  if (license) node.append(link(license[2], license[1]));
  if (item.url && /^https?:\/\//i.test(item.url)) node.append(' · ', link(item.url, '原图'));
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
    const presets = document.querySelectorAll<HTMLButtonElement>('[data-split]');
    const apply = () => {
      this.element.style.setProperty('--split', `${this.slider.value}%`);
      const mode = this.slider.value === '0' || this.slider.value === '100' ? this.slider.value : '50';
      this.element.classList.toggle('split-view', mode === '50');
      for (const button of presets) button.setAttribute('aria-pressed', String(button.dataset.split === mode));
    };
    for (const button of presets) {
      button.onclick = () => { this.slider.value = button.dataset.split!; apply(); };
    }
    this.slider.oninput = apply;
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
    this.slider.dispatchEvent(new Event('input'));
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
