import { SCREEN_W, SCREEN_H } from './constants.js';
import { Game } from './game.js';
import { resumeAudio } from './audio.js';

const canvas = document.getElementById('game');
const ctx = canvas.getContext('2d');

// The game always draws in a fixed 480×854 logical coordinate space, but the
// canvas's actual pixel buffer is sized up to the device's real pixel ratio
// (and the 2D context pre-scaled to match) so the CSS stretch onto a much
// bigger, high-density phone screen renders crisp instead of blurry/blocky.
function resize() {
  const scale = Math.min(window.innerWidth / SCREEN_W, window.innerHeight / SCREEN_H);
  canvas.style.width = `${Math.round(SCREEN_W * scale)}px`;
  canvas.style.height = `${Math.round(SCREEN_H * scale)}px`;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(SCREEN_W * dpr);
  canvas.height = Math.round(SCREEN_H * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
window.addEventListener('resize', resize);
window.addEventListener('orientationchange', resize);
resize();

function gamePos(clientX, clientY) {
  const r = canvas.getBoundingClientRect();
  const sx = SCREEN_W / r.width, sy = SCREEN_H / r.height;
  return [(clientX - r.left) * sx, (clientY - r.top) * sy];
}

async function boot() {
  const game = new Game(ctx);
  window.__game = game; // dev/debug hook
  // Keep the splash + progress bar up for at least 5s, filling the bar over that
  // time, then hide once assets have also finished loading.
  const loadingBar = document.getElementById('loadingBar');
  const MIN_LOADING_MS = 5000;
  const startedAt = performance.now();
  let preloadDone = false;
  game.preload().then(() => { preloadDone = true; });
  await new Promise(resolve => {
    (function tick() {
      const elapsed = performance.now() - startedAt;
      const frac = Math.min(elapsed / MIN_LOADING_MS, 1);
      if (loadingBar) loadingBar.style.width = Math.round(frac * 100) + '%';
      if (elapsed >= MIN_LOADING_MS && preloadDone) resolve();
      else requestAnimationFrame(tick);
    })();
  });
  document.getElementById('loading').style.display = 'none';

  // Dev shortcut: open localhost:8000/#entry to jump straight to the highscore
  // name-entry screen (with a demo qualifying score) instead of playing a full
  // level. Handy for iterating on that screen. Remove before shipping.
  if (location.hash === '#entry') {
    game.resultDiff = 'easy';
    game.resultScore = 12450;
    game._goToResults();
    game.resultEmoji = 4;        // deer
    game.resultName = 'אריאל';
    game.resultSubmitted = false;
  }

  // Name entry (results screen, when a run qualifies for the daily board) is
  // typed through this hidden real <input> so mobile browsers open their
  // on-screen keyboard — canvas text has nothing focusable to trigger that.
  const nameInput = document.getElementById('nameInput');
  let nameEntryWasActive = false;
  const isNameEntryActive = () => game.state === 'results' && !game.resultSubmitted && game.resultQualifiesDaily;
  nameInput.addEventListener('input', () => { game.resultName = nameInput.value.slice(0, 12); });

  let audioUnlocked = false;
  const unlockAudio = () => { if (!audioUnlocked) { resumeAudio(); audioUnlocked = true; } };

  canvas.addEventListener('pointerdown', e => {
    unlockAudio();
    e.preventDefault();
    // Mobile browsers only allow opening the on-screen keyboard from a real
    // user gesture — this tap is one, so use it as a guaranteed fallback in
    // case the automatic focus (in the render loop below) got blocked.
    if (isNameEntryActive()) nameInput.focus({ preventScroll: true });
    const [x, y] = gamePos(e.clientX, e.clientY);
    game.handlePointerDown(x, y);
  }, { passive: false });
  canvas.addEventListener('pointermove', e => {
    game.hoverPos = e.pointerType === 'mouse' ? gamePos(e.clientX, e.clientY) : null;
  });
  canvas.addEventListener('pointerleave', () => { game.hoverPos = null; });
  canvas.addEventListener('contextmenu', e => e.preventDefault());

  window.addEventListener('keydown', e => {
    unlockAudio();
    game.handleKeyDown(e);
    if ([' ', 'Escape', 'ArrowUp'].includes(e.key)) e.preventDefault();
  });
  window.addEventListener('keyup', e => game.handleKeyUp(e));

  let last = performance.now();
  let inactiveStreak = 0;
  function loop(now) {
    const dt = Math.min(50, now - last);
    last = now;
    game.step(dt);

    const active = isNameEntryActive();
    if (active) {
      inactiveStreak = 0;
      if (!nameEntryWasActive) {
        nameInput.value = game.resultName || '';
        nameInput.focus({ preventScroll: true });
      }
    } else if (nameEntryWasActive) {
      // Require a few consecutive inactive frames before blurring — guards
      // against a one-frame flicker yanking the keyboard shut right after it opens.
      inactiveStreak++;
      if (inactiveStreak > 5) { nameInput.blur(); nameEntryWasActive = false; inactiveStreak = 0; }
    }
    if (active) nameEntryWasActive = true;

    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
}

boot();
