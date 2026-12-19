import { credit } from './compare.ts';
import { byId, choice } from './dom.ts';
import { image } from './loader.ts';
import type { Media } from './schema.d.ts';

// A short sequence, not a second map. A stop only exists if its render
// was released with this model. Deep links bypass even the image downloads.
const itinerary = [
  ['gate', '北院东门', '北院'],
  ['xiangyu', '翔宇楼', '北院'],
  ['boling-opening', '校史馆', '北院'],
  ['bridge-motto-east', '二纬路天桥', '两院之间'],
  ['chuanjian', '传鉴楼', '南院'],
  ['athletic-front', '西看台', '南院'],
  ['court', '北院篮球场', '北院'],
];

function swipe(area: HTMLElement, move: (step: number) => void) {
  let start: Touch | undefined;
  area.ontouchstart = e => { start = e.touches.length === 1 ? e.touches[0] : undefined; };
  area.ontouchend = e => {
    if (!start) return;
    const dx = e.changedTouches[0].clientX - start.clientX;
    const dy = e.changedTouches[0].clientY - start.clientY;
    start = undefined;
    if (Math.abs(dx) > Math.max(42, Math.abs(dy) * 1.6)) move(dx < 0 ? 1 : -1);
  };
}

function center(container: HTMLElement, button: HTMLElement) {
  container.scrollLeft = button.offsetLeft - (container.clientWidth - button.offsetWidth) / 2;
}

export interface Collection {
  readonly prints: Media[];
  readonly cover: HTMLElement;
  readonly available: boolean;
  readonly active: boolean;
  readonly id: string;
  show(): void;
  hide(): void;
}

export function collection(): Collection {
  const prints: Media[] = JSON.parse(byId('prints-data').textContent!);
  const cover = byId('cover');
  const slides = itinerary.flatMap(([id, name, region]) => {
    const print = prints.find(p => p.view_id === id);
    return print ? [{ print, name, region }] : [];
  }).slice(0, 5);
  const stills = byId('stills');
  const panes = byId('panes');
  let current = 0;
  function select(index: number) {
    current = (index + slides.length) % slides.length;
    const { name, region } = slides[current];
    byId('story-region').textContent = region;
    byId('story-name').textContent = name.startsWith(region) ? name.slice(region.length) : name;
    for (let i = 0; i < slides.length; i++) {
      stills.children[i].setAttribute('aria-current', String(i === current));
      panes.children[i].classList.toggle('on', i === current);
    }
    center(stills, stills.children[current] as HTMLElement);
  }
  function show() {
    if (!slides.length) return;
    cover.hidden = false;
    byId('world').inert = true;
    if (!stills.childElementCount) {
      for (const [i, { print, name }] of slides.entries()) {
        const hero = new Image();
        hero.alt = `${print.title} · 模型渲染`;
        hero.fetchPriority = i ? 'low' : 'high';
        hero.src = image(print);
        hero.draggable = false;
        panes.append(hero);
        const item = choice(stills, () => select(i), name);
        item.dataset.scene = print.view_id;
      }
    }
    select(current);
  }
  const move = (step: number) => select(current + step);
  byId('previous-scene').onclick = () => move(-1);
  byId('next-scene').onclick = () => move(1);
  swipe(panes, move);
  byId('frontispiece').hidden = byId('to-cover').hidden = !slides.length;
  if (!location.hash) show();
  window.addEventListener('keydown', e => {
    if (cover.hidden || e.altKey || e.ctrlKey || e.metaKey || e.isComposing || document.querySelector('dialog[open]')) return;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault();
      move(e.key === 'ArrowLeft' ? -1 : 1);
      if (stills.contains(document.activeElement)) (stills.children[current] as HTMLElement).focus({ preventScroll: true });
    }
  });
  return {
    prints, cover, show, available: slides.length > 0,
    get active() { return !cover.hidden; },
    get id() { return slides[current].print.view_id; },
    hide() { cover.hidden = true; byId('world').inert = false; },
  };
}

export function gallery(prints: Media[], visit: (id: string) => void, onClose: () => void) {
  const album = byId<HTMLDialogElement>('album');
  const print = byId<HTMLImageElement>('print');
  const strip = byId('strip');
  let page = 0;
  const observe = new IntersectionObserver(entries => {
    for (const { target, isIntersecting } of entries) {
      if (!isIntersecting) continue;
      const thumb = target as HTMLImageElement;
      thumb.src = image(prints[Number(thumb.dataset.index)]);
      observe.unobserve(thumb);
    }
  }, { root: strip, rootMargin: '120px' });
  const thumbnails = prints.map((item, i) => {
    const thumb = new Image();
    thumb.alt = '';
    thumb.dataset.index = String(i);
    const button = choice(strip, () => display(i), thumb);
    button.title = item.title;
    button.setAttribute('aria-label', item.title);
    observe.observe(thumb);
    return button;
  });
  function display(index: number) {
    thumbnails[page].removeAttribute('aria-current');
    page = (index + prints.length) % prints.length;
    const item = prints[page];
    byId('album-title').textContent = item.title;
    byId('folio').textContent = `${page + 1} / ${prints.length}`;
    print.alt = item.title;
    print.src = image(item);
    credit(byId('print-credit'), item);
    thumbnails[page].setAttribute('aria-current', 'true');
    center(strip, thumbnails[page]);
  }
  byId('prev').onclick = () => display(page - 1);
  byId('next').onclick = () => display(page + 1);
  swipe(print, step => display(page + step));
  byId('close-gallery').onclick = () => album.close();
  byId('visit').onclick = () => { album.close(); visit(prints[page].view_id); };
  album.onclose = onClose;
  album.onkeydown = e => {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault();
      display(page + (e.key === 'ArrowRight' ? 1 : -1));
      if (strip.contains(document.activeElement)) thumbnails[page].focus({ preventScroll: true });
    }
    if (!e.repeat && e.key.toLowerCase() === 'g') { e.stopPropagation(); album.close(); }
  };
  return {
    get active() { return album.open; },
    open(id: string) {
      album.showModal();
      display(Math.max(0, prints.findIndex(item => item.view_id === id)));
    },
    close() { album.close(); },
  };
}
