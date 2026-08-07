import { SCREEN_W, SCREEN_H } from './constants.js';
import { pixelText } from './text.js';

const THEME_SKY = {
  savannah: ['#ffdc8c', '#ffb454'],
  jungle: ['#bfe8c8', '#3c8c32'],
  safari: ['#bfe0f0', '#8cc8e6'],
  desert: ['#ffe8b4', '#e6a03c'],
};
const THEME_GROUND = {
  savannah: '#8b5a2b', jungle: '#3a6b28', safari: '#7a6a4a', desert: '#dec47a',
};

export function drawBackground(ctx, theme, camX, tick, groundY) {
  const [top, bot] = THEME_SKY[theme] || THEME_SKY.savannah;
  const g = ctx.createLinearGradient(0, 0, 0, groundY);
  g.addColorStop(0, top); g.addColorStop(1, bot);
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, SCREEN_W, groundY);

  // sun
  ctx.fillStyle = 'rgba(255,240,140,0.9)';
  ctx.beginPath(); ctx.arc(SCREEN_W - 70, 70, 34, 0, Math.PI * 2); ctx.fill();

  // parallax hills
  const parallax = camX * 0.3;
  ctx.fillStyle = 'rgba(0,0,0,0.08)';
  for (let i = -1; i < 4; i++) {
    const hx = i * 260 - (parallax % 260);
    ctx.beginPath();
    ctx.ellipse(hx, groundY - 10, 160, 70, 0, Math.PI, 0);
    ctx.fill();
  }
  if (theme === 'jungle' || theme === 'savannah') {
    ctx.fillStyle = 'rgba(20,60,20,0.35)';
    for (let i = -1; i < 6; i++) {
      const tx = i * 190 - (parallax * 0.6 % 190);
      ctx.beginPath();
      ctx.moveTo(tx, groundY - 40);
      ctx.lineTo(tx - 30, groundY);
      ctx.lineTo(tx + 30, groundY);
      ctx.closePath(); ctx.fill();
    }
  }
}

export function drawGround(ctx, theme, groundY) {
  const col = THEME_GROUND[theme] || '#8b5a2b';
  ctx.fillStyle = col;
  ctx.fillRect(0, groundY + 8, SCREEN_W, SCREEN_H - groundY - 8);
  ctx.fillStyle = theme === 'desert' ? '#c69a5a' : '#5a9a3c';
  ctx.fillRect(0, groundY, SCREEN_W, 10);
}

const PLAT_COLORS = { dirt: '#8b5a2b', rock: '#6e645a', log: '#8c5a32', ice: '#b4dcf0' };
export function drawPlatform(ctx, plat, style, camX) {
  const sx = plat.x - camX;
  if (sx + plat.w < 0 || sx > SCREEN_W) return;
  ctx.fillStyle = PLAT_COLORS[style] || '#8b5a2b';
  ctx.beginPath();
  ctx.roundRect(sx, plat.y, plat.w, plat.h, 4);
  ctx.fill();
  ctx.fillStyle = style === 'ice' ? '#e8f6ff' : 'rgba(255,255,255,0.25)';
  ctx.fillRect(sx, plat.y, plat.w, 4);
}

export function drawHazard(ctx, hz, htype, camX, tick) {
  const sx = hz.x - camX;
  if (sx + hz.w < 0 || sx > SCREEN_W) return;
  if (htype === 'river') {
    ctx.fillStyle = `rgb(${50 + Math.round(20 * Math.sin(tick * 0.05))},120,200)`;
    ctx.fillRect(sx, hz.y, hz.w, hz.h);
    ctx.strokeStyle = '#78b4f0'; ctx.lineWidth = 2;
    for (let wy = hz.y + 4; wy < hz.y + hz.h; wy += 8) {
      const ox = 5 * Math.sin(tick * 0.07 + wy * 0.15);
      ctx.beginPath(); ctx.moveTo(sx + ox, wy); ctx.lineTo(sx + hz.w / 2 + ox, wy); ctx.stroke();
    }
  } else if (htype === 'quicksand') {
    ctx.fillStyle = '#ac8a52';
    ctx.beginPath(); ctx.roundRect(sx, hz.y, hz.w, hz.h, 8); ctx.fill();
    ctx.strokeStyle = '#806238'; ctx.lineWidth = 2; ctx.stroke();
    for (let i = 0; i < 3; i++) {
      const wy = hz.y + 8 + i * 9;
      const ox = 5 * Math.sin(tick * 0.03 + i * 2.1);
      ctx.beginPath(); ctx.moveTo(sx + 14 + ox, wy); ctx.lineTo(sx + hz.w - 14 + ox, wy); ctx.stroke();
    }
  } else if (htype === 'lava') {
    ctx.fillStyle = '#c83c14';
    ctx.beginPath(); ctx.roundRect(sx, hz.y, hz.w, hz.h, 4); ctx.fill();
    ctx.fillStyle = '#ffaa28';
    ctx.fillRect(sx, hz.y, hz.w, 4);
    for (let i = 0; i < 3; i++) {
      const fx = sx + 20 + i * (hz.w - 40) / 2;
      const pulse = 4 + 2 * Math.sin(tick * 0.1 + i * 2);
      ctx.fillStyle = '#ffc83c';
      ctx.beginPath(); ctx.arc(fx, hz.y + 2, pulse, 0, Math.PI * 2); ctx.fill();
    }
  }
}

export function drawCoin(ctx, coin, camX, tick, coinImg) {
  if (coin.collected) return;
  const sx = coin.x - camX;
  if (sx < -80 || sx > SCREEN_W + 80) return;
  const bob = 3 * Math.sin(tick * 0.09 + coin.x * 0.01);
  const sy = coin.y + bob;
  if (coinImg) {
    ctx.drawImage(coinImg, sx - 30, sy - 30, 60, 60);
  } else {
    ctx.fillStyle = '#b48200';
    ctx.beginPath(); ctx.arc(sx, sy, 28, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#ffd728';
    ctx.beginPath(); ctx.arc(sx, sy, 24, 0, Math.PI * 2); ctx.fill();
  }
  if (coin.shining) {
    const progress = 1 - Math.max(0, coin.shineEndTick - tick) / 45;
    const pulse = Math.sin(progress * Math.PI);
    const rayLen = 20 * pulse;
    if (rayLen > 1) {
      for (let i = 0; i < 8; i++) {
        const angle = (i * 45) * Math.PI / 180;
        const isMain = i % 2 === 0;
        const base = isMain ? 33 : 30;
        const len = isMain ? rayLen : rayLen * 2 / 3;
        ctx.strokeStyle = isMain ? '#ffffc8' : '#ffeb82';
        ctx.lineWidth = isMain ? 3 : 2;
        ctx.beginPath();
        ctx.moveTo(sx + Math.cos(angle) * base, sy + Math.sin(angle) * base);
        ctx.lineTo(sx + Math.cos(angle) * (base + len), sy + Math.sin(angle) * (base + len));
        ctx.stroke();
      }
    }
  }
}

export function drawPowerCoin(ctx, x, y, color, camX, tick, coinImg) {
  const sx = x - camX;
  const bob = 3 * Math.sin(tick * 0.09 + x * 0.01);
  const sy = y + bob;
  if (coinImg) {
    ctx.drawImage(coinImg, sx - 30, sy - 30, 60, 60);
  } else {
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.arc(sx, sy, 30, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.stroke();
  }
}

export function drawBowl(ctx, x, y, camX, full, color, bowlImg) {
  const sx = x - camX - 66;
  if (bowlImg) { ctx.drawImage(bowlImg, sx, y - 30, 40, 40); return; }
  ctx.fillStyle = full ? color : '#5a4a3a';
  ctx.beginPath(); ctx.roundRect(sx, y - 30, 40, 15, 4); ctx.fill();
}
