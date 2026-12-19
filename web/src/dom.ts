export const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
export const zones = { north: '北院', south: '南院', link: '二纬路' };

export function label(text: string, tag = 'span') {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

export function icon(name: string) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '#' + name);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}

export function choice(parent: HTMLElement, action: () => void, ...content: (Node | string)[]) {
  const button = document.createElement('button');
  button.append(...content);
  button.onclick = action;
  parent.append(button);
  return button;
}
