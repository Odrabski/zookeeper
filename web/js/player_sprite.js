// Player (zookeeper) sprite loading — mirrors _load_player_frames in game.py.
const PLAYER_H = 160;
const FEED_H = 150;

async function loadImg(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });
}
function scaleToH(img, targetH) {
  const c = document.createElement('canvas');
  const w = Math.max(1, Math.round(img.width * targetH / img.height));
  c.width = w; c.height = targetH;
  c.getContext('2d').drawImage(img, 0, 0, w, targetH);
  return c;
}

export const playerSprites = {
  run: [], jump: [], feed: [], duck: null, ready: null, loaded: false,
};

export async function loadPlayerSprites() {
  const base = 'assets/animals/zookeeper/';
  const runFiles = ['run0.png', 'run6.png', 'run0002.png', 'run5.png', 'run0001.png', 'run0000.png'];
  const jumpFiles = ['jumpo1.png', 'jumpo2.png', 'jumpo3.png'];
  const feedFiles = ['feedme0.png', 'feedme1.png'];
  for (const f of runFiles) { try { playerSprites.run.push(scaleToH(await loadImg(base + f), PLAYER_H)); } catch (e) {} }
  for (const f of jumpFiles) { try { playerSprites.jump.push(scaleToH(await loadImg(base + f), PLAYER_H)); } catch (e) {} }
  for (const f of feedFiles) { try { playerSprites.feed.push(scaleToH(await loadImg(base + f), FEED_H)); } catch (e) {} }
  try { playerSprites.duck = scaleToH(await loadImg(base + 'jumpo3.png'), PLAYER_H); } catch (e) {}
  try { playerSprites.ready = await loadImg(base + 'zookeeper_ready.png'); } catch (e) {}
  playerSprites.loaded = true;
}

/** Draws the player. cx,cy = feet position (cy = bottom). */
export function drawPlayer(ctx, cx, cy, state, invinc, feedTimer, jumpLaunch, landTimer, duckTimer, tick) {
  if (state === 'dead') return;
  if (state === 'run' && landTimer >= 10) {
    const t = 14 - landTimer;
    ctx.fillStyle = 'rgba(214,196,158,0.8)';
    for (const [dx, dy] of [[-10, -2], [10, -2], [-16, -6], [16, -6]]) {
      const r = Math.max(1, 2 + t - Math.abs(dx) / 12);
      ctx.beginPath(); ctx.arc(cx + dx * (1 + t) / 2, cy + dy, r, 0, Math.PI * 2); ctx.fill();
    }
  }
  if (invinc > 0 && Math.floor(invinc / 6) % 2 === 0) return;
  let frame = null, dy = 0, dx = 0;
  if (duckTimer > 0 && playerSprites.duck) frame = playerSprites.duck;
  else if (state === 'feed' && playerSprites.feed.length) {
    frame = feedTimer > 84 - 20 ? playerSprites.feed[0] : playerSprites.feed[Math.min(1, playerSprites.feed.length - 1)];
    dy = 5; dx = frame === playerSprites.feed[1] ? 3 : 0;
  } else if (state === 'jump' && playerSprites.jump.length) {
    frame = jumpLaunch > 0 ? playerSprites.jump[0] : playerSprites.jump[1];
  } else if (state === 'run' && landTimer > 0 && playerSprites.jump.length > 2) {
    frame = playerSprites.jump[2];
  } else if (playerSprites.run.length) {
    const idx = Math.floor(tick / 110) % playerSprites.run.length;
    frame = playerSprites.run[idx];
  }
  if (!frame) return;
  ctx.drawImage(frame, cx - frame.width / 2 + dx, cy - frame.height + dy);
}
