import { LoadingManager } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import validate from 'campus:manifest';
import type { Media } from './schema.d.ts';

function consume(element: HTMLElement): ArrayBuffer {
  const data = element.textContent!;
  element.remove();
  element.textContent = '';
  if (Uint8Array.fromBase64) return Uint8Array.fromBase64(data).buffer;
  const binary = atob(data);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

async function modelBytes() {
  const block = document.getElementById('campus-glb');
  if (block) return consume(block);
  const source = document.querySelector<HTMLMetaElement>('#campus-source');
  if (!source || !/^https?:$/.test(location.protocol)) throw new Error('缺少离线模型');
  const response = await fetch(`./${source.content}`, { mode: 'same-origin' });
  if (!response.ok) throw new Error(`无法读取模型：HTTP ${response.status}`);
  return response.arrayBuffer();
}

export async function loadCampus() {
  const manager = new LoadingManager();
  manager.setURLModifier(url => {
    if (!/^(blob:|data:)/.test(url)) throw new Error('模型含外部资源');
    return url;
  });
  const bytes = await modelBytes();
  document.getElementById('status')!.textContent = '正在加载材质…';
  const { scene } = await new GLTFLoader(manager).parseAsync(bytes, '');
  const root = scene.getObjectByName('CampusRoot');
  if (!root || typeof root.userData.campus_manifest !== 'string') throw new Error('缺少校园数据');
  const manifest: unknown = JSON.parse(root.userData.campus_manifest);
  delete root.userData.campus_manifest;
  if (!validate(manifest)) throw new Error(`校园数据格式错误：${validate.errors?.[0].instancePath}`);
  return { scene, manifest };
}

const urls = new Map<string, string>();
export function image(media: Media): string {
  if (document.getElementById('campus-source')) return `./${encodeURIComponent(media.file)}`;
  const existing = urls.get(media.id);
  if (existing) return existing;
  const block = document.getElementById(`media-${media.id}`);
  if (!(block instanceof HTMLScriptElement)) throw new Error('缺少已发布图像');
  const url = URL.createObjectURL(new Blob([consume(block)], { type: block.type }));
  urls.set(media.id, url);
  return url;
}

export function releaseImages() {
  urls.forEach(url => URL.revokeObjectURL(url));
  urls.clear();
}
