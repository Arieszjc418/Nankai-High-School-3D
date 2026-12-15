import { loadCampus } from './loader.ts';
import { bindUI } from './ui.ts';
import { Viewer } from './viewer.ts';

loadCampus().then(campus => {
  const viewer = new Viewer(campus.scene, campus.manifest);
  bindUI(viewer, campus.manifest, campus.image);
  window.addEventListener('pagehide', event => {
    if (!event.persisted) {
      viewer.dispose();
      campus.dispose();
    }
  });
}).catch(error => {
  const status = document.getElementById('status')!;
  status.hidden = false;
  status.textContent = `校园图志无法加载：${error.message}`;
  console.error(error);
});
