import type { Viewer } from './viewer.ts';

export function bindWalkInput(viewer: Viewer, onUnlock: () => void) {
  const { canvas, state } = viewer;
  const pad = document.getElementById('pad')!;
  const thumb = document.getElementById('thumb')!;
  const hint = document.getElementById('mouse-hint')!;
  const sensitivity = document.querySelector<HTMLInputElement>('#sensitivity')!;
  const value = document.querySelector<HTMLOutputElement>('#sensitivity-value')!;
  document.body.classList.toggle('touch', matchMedia('(pointer: coarse)').matches);
  let gain = 1;
  sensitivity.oninput = () => {
    gain = sensitivity.valueAsNumber / 100;
    value.value = `${sensitivity.value}%`;
  };

  // Each contact keeps its role until release, even after crossing the centre line.
  let moveId: number | null = null, lookId: number | null = null;
  let originX = 0, originY = 0, radius = 0;
  let lastX = 0, lastY = 0, clickToLock = false;
  let lockState: 'idle' | 'pending' | 'active' = 'idle';
  const locked = () => document.pointerLockElement === canvas;
  function stopStick() {
    moveId = null;
    state.stick.set(0, 0);
    state.sprint = 0;
    pad.classList.remove('active', 'running');
    pad.style.transform = thumb.style.transform = '';
  }

  function reset() {
    state.stop();
    if (moveId !== null) {
      if (canvas.hasPointerCapture(moveId)) canvas.releasePointerCapture(moveId);
      stopStick();
    }
    if (lookId !== null && canvas.hasPointerCapture(lookId)) canvas.releasePointerCapture(lookId);
    lookId = null;
  }

  function release() {
    reset();
    lockState = 'idle';
    document.body.classList.remove('locked');
    if (locked()) document.exitPointerLock();
  }

  function lock() {
    if (document.body.classList.contains('touch') || !canvas.requestPointerLock || lockState !== 'idle') return;
    lockState = 'pending';
    if (locked()) return;
    // Must run synchronously in the button/key gesture, including on resume.
    try { canvas.requestPointerLock()?.catch(denied); }
    catch (error) {
      if (!(error instanceof DOMException)) throw error;
      denied();
    }
  }

  function denied() {
    if (lockState === 'active') return;
    lockState = 'idle';
    hint.textContent = '按住鼠标拖动环视';
  }
  if (!canvas.requestPointerLock) denied();
  document.addEventListener('pointerlockerror', denied);
  document.addEventListener('pointerlockchange', () => {
    if (locked()) {
      // A late grant after opening a menu is not permission to resume.
      if (lockState === 'idle' || state.mode !== 'walk') { document.exitPointerLock(); return; }
      lockState = 'active';
      hint.textContent = '单击画面锁定鼠标';
      document.body.classList.add('locked');
    } else if (lockState === 'active') {
      // An old release can arrive while a quick map close is requesting
      // another lock. Only an acquired lock can be lost to the browser.
      onUnlock();
    }
  });
  document.addEventListener('mousemove', e => {
    if (lockState !== 'idle' && locked() && (e.movementX || e.movementY)) {
      viewer.look(e.movementX, e.movementY, .0025 * gain);
    }
  });
  function blur() {
    if (lockState === 'idle') reset();
    else onUnlock();
  }
  window.addEventListener('blur', blur);
  window.addEventListener('pagehide', blur);
  document.addEventListener('visibilitychange', () => { if (document.hidden) blur(); });

  function start(e: PointerEvent) {
    if (lockState !== 'idle' || locked() || e.button !== 0) return;
    const touch = e.pointerType === 'touch';
    document.body.classList.toggle('touch', touch);
    if (touch && e.clientX < innerWidth / 2 && !document.body.classList.contains('clean')) {
      if (moveId !== null) return;
      moveId = e.pointerId;
      const rect = pad.getBoundingClientRect();
      originX = e.clientX;
      originY = e.clientY;
      radius = rect.width * .32;
      pad.style.transform = `translate(${originX - rect.x - rect.width / 2}px,${originY - rect.y - rect.height / 2}px)`;
      pad.classList.add('active');
    } else {
      if (lookId !== null) return;
      lookId = e.pointerId;
      lastX = e.clientX;
      lastY = e.clientY;
      clickToLock = e.pointerType === 'mouse' && !!canvas.requestPointerLock;
    }
    canvas.setPointerCapture(e.pointerId);
  }

  canvas.onpointermove = e => {
    if (e.pointerId === moveId) {
      const x = (e.clientX - originX) / radius, y = (e.clientY - originY) / radius;
      const distance = Math.hypot(x, y);
      const scale = 1 / Math.max(1, distance);
      thumb.style.transform = `translate(${radius * x * scale}px,${radius * y * scale}px)`;
      // A small radial dead zone avoids drift under a resting thumb.
      const sprint = Math.min(1, Math.max(0, (distance - 1) / .6));
      const speed = distance < .1 ? 0 : (Math.min(1, distance) - .1) / (.9 * distance);
      state.stick.set(x * speed, y * speed);
      state.sprint = sprint;
      pad.classList.toggle('running', sprint > 0);
      viewer.request();
    } else if (e.pointerId === lookId) {
      const dx = e.clientX - lastX, dy = e.clientY - lastY;
      if (clickToLock && dx * dx + dy * dy < 16) return;
      clickToLock = false;
      lastX = e.clientX;
      lastY = e.clientY;
      viewer.look(dx, dy, (e.pointerType === 'mouse' ? .005 : .006) * gain);
    }
  };
  canvas.onpointerup = e => {
    if (e.pointerId !== lookId || !clickToLock) return;
    lookId = null;
    lock();
  };
  canvas.onpointercancel = canvas.onlostpointercapture = e => {
    if (e.pointerId === moveId) stopStick();
    if (e.pointerId === lookId) lookId = null;
  };
  return { start, reset, release, lock };
}
