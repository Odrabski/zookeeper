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
  await game.preload();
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
  // typed through a real <input>. Mobile browsers only open — and keep open —
  // their on-screen keyboard when a genuine user tap focuses a real, on-screen
  // input; a programmatic focus() (e.g. from the render loop) just flashes the
  // keyboard and lets iOS dismiss it again. So instead of hiding the input and
  // trying to focus it ourselves, we park it invisibly right on top of the
  // on-canvas name field and let the player's own tap do the focusing.
  const nameInput = document.getElementById('nameInput');
  const isNameEntryActive = () => game.state === 'results' && !game.resultSubmitted && game.resultQualifiesDaily;
  nameInput.addEventListener('input', () => { game.resultName = nameInput.value.slice(0, 12); });

  // The writable strip of the name plank, in the game's 480×854 logical space:
  // the left part of the sign, stopping short of the avatar circle on the right.
  // Derived from _resSignRects()/_renderResults so it tracks any layout change.
  function nameFieldLogicalRect() {
    const S = game._resSignRects();
    const left = S.SIGN_X + 18;
    const avatarLeft = S.SIGN_X + S.CIRC_X - S.CIRC_R;
    const right = Math.min(avatarLeft - 6, S.SIGN_X + S.SIGN_W - 18);
    const top = S.ENTRY_SIGN_Y + 24;
    const bottom = S.ENTRY_SIGN_Y + S.SIGN_H - 24;
    return { x: left, y: top, w: right - left, h: bottom - top };
  }
  // Map that logical rect onto the canvas's real on-screen pixels and size the
  // input to match (position:fixed → viewport coords, same as getBoundingClientRect).
  function positionNameInput() {
    const f = nameFieldLogicalRect();
    const r = canvas.getBoundingClientRect();
    const sx = r.width / SCREEN_W, sy = r.height / SCREEN_H;
    nameInput.style.left = `${r.left + f.x * sx}px`;
    nameInput.style.top = `${r.top + f.y * sy}px`;
    nameInput.style.width = `${f.w * sx}px`;
    nameInput.style.height = `${f.h * sy}px`;
  }

  let audioUnlocked = false;
  const unlockAudio = () => { if (!audioUnlocked) { resumeAudio(); audioUnlocked = true; } };

  canvas.addEventListener('pointerdown', e => {
    unlockAudio();
    e.preventDefault();
    // Field taps land on the transparent <input> overlaid above the canvas (it
    // focuses natively, opening the keyboard), so they never reach here. Taps
    // that do reach the canvas during name entry — avatar, Save/Cancel — must
    // not steal focus away, or the keyboard would close; preventDefault above
    // already suppresses the default blur, so there's nothing to do for them.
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
    // Swallow the game's control keys so the page doesn't scroll/act on them —
    // but not while typing a name, where Space is a legitimate character and
    // the focused input needs the keys.
    if (!isNameEntryActive() && [' ', 'Escape', 'ArrowUp'].includes(e.key)) e.preventDefault();
  });
  window.addEventListener('keyup', e => game.handleKeyUp(e));

  // A mouse/trackpad device (fine pointer + real hover) has no on-screen
  // keyboard to flicker, so auto-focus is safe there; touch devices don't match.
  const canAutoFocus = window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  let last = performance.now();
  let nameInputShown = false;
  function loop(now) {
    const dt = Math.min(50, now - last);
    last = now;
    game.step(dt);

    // Keep the transparent <input> shown and parked over the name field while
    // entry is active (so a tap focuses it and the keyboard stays up), and put
    // it away — blurring, which closes the keyboard — as soon as it isn't.
    const active = isNameEntryActive();
    if (active) {
      if (!nameInputShown) {
        nameInput.value = game.resultName || '';
        nameInput.style.display = 'block';
        positionNameInput();
        // On mouse/trackpad devices, auto-focusing is safe and lets you type
        // right away. Touch devices are intentionally left to tap the field —
        // there, a programmatic focus() only flashes the keyboard shut.
        if (canAutoFocus) nameInput.focus({ preventScroll: true });
        nameInputShown = true;
      }
      positionNameInput();
    } else if (nameInputShown) {
      nameInput.blur();
      nameInput.style.display = 'none';
      nameInputShown = false;
    }

    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
}

boot();
