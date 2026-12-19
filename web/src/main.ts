import { collection } from './collection.ts';
import { loadCampus, releaseImages } from './loader.ts';
import { bindUI } from './ui.ts';
import { Viewer } from './viewer.ts';

async function start() {
  const edition = collection();
  const campus = await loadCampus();
  const viewer = new Viewer(campus.scene, campus.manifest);
  bindUI(viewer, campus.manifest, edition);
  window.addEventListener('pagehide', event => {
    if (!event.persisted) {
      viewer.dispose();
      releaseImages();
    }
  });
}

start().catch(error => {
  const status = document.getElementById('status')!;
  document.getElementById('loading')!.hidden = true;
  status.hidden = false;
  status.textContent = `三维校园无法加载：${error.message}`;
  console.error(error);
});
