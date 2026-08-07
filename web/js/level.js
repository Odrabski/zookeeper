import { LEVELS, ANIMAL_BASE_H } from './constants.js';
import { FeedingStation, Coin } from './entities.js';

// Measured pixel half-widths (mirrors _ANIMAL_HALF_W in game.py)
const ANIMAL_HALF_W = {
  bear: 121, ostrich: 85, horse: 38, panda: 44, gorilla: 49, lion: 47, kangaroo: 48,
  peacock: 41, hippo: 41, elephant: 63, zebra: 58, leopard: 76, giraffe: 29, penguins: 42,
  boar: 40, parrot: 32, goat: 39, rooster: 36, hedgehog: 31, rabbit: 28, tortoise: 42,
  flamingo: 31, babboon: 69, cow: 47, deer: 42, eagle: 28, fox: 48, hamster: 41,
  panther: 48, owl: 47, koala: 48,
};

const ALL_ANIMALS = Object.keys(ANIMAL_BASE_H);
const SHORT_ANIMALS = new Set(['tortoise', 'flamingo', 'rabbit', 'hedgehog', 'rooster', 'parrot', 'boar', 'goat']);
const DOUBLE_ANIMALS = new Set(['bear', 'gorilla', 'ostrich']);

function pick(queue, pool) {
  const forbidden = new Set();
  if (queue.length >= 1) forbidden.add(queue[queue.length - 1]);
  if (queue.length >= 2) forbidden.add(queue[queue.length - 2]);
  const opts = pool.filter(a => !forbidden.has(a));
  const src = opts.length ? opts : pool;
  return src[Math.floor(Math.random() * src.length)];
}
function shuffle(arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

export class LevelState {
  constructor(idx, difficulty) {
    const src = LEVELS[idx];
    this.ld = { ...src, platforms: src.platforms.map(p => ({ ...p })), feeders: src.feeders.map(f => ({ ...f })), coins: src.coins.map(c => ({ ...c })) };
    this.difficulty = difficulty;
    this.groundY = this.ld.ground_y;
    this.platforms = this.ld.platforms.map(p => ({ x: p.x, y: p.y, w: p.w, h: p.h }));
    this.pstyles = this.ld.platforms.map(p => p.style);
    this.hazards = []; this.htypes = [];
    this.feeders = this.ld.feeders.map(f => new FeedingStation(f.x, f.y, f.animal));
    this._segCount = 0;

    const TARGET_N = 20, STEP = 900;
    if (this.feeders.length < TARGET_N) {
      const extra = TARGET_N - this.feeders.length;
      let lastX = this.feeders.length ? Math.max(...this.feeders.map(f => f.x)) : 200;
      const hzChance = difficulty.hz_density;
      for (let i = 0; i < extra; i++) {
        const x = lastX + STEP * (i + 1);
        const y = i % 2 === 0 ? 610 : 570;
        this.platforms.push({ x: x - 130, y, w: 260, h: 18 });
        this.pstyles.push(['dirt', 'rock', 'log'][i % 3]);
        this.feeders.push(new FeedingStation(x, y, '?'));
        this._segCount++;
        if (difficulty.key === 'easy' && this._segCount % 4 === 2) this.addHazard(x + 450, 'quicksand');
        else if (Math.random() < hzChance) this.addHazard(x + 450, this.hazardType());
      }
      const newWW = Math.max(this.ld.world_w, Math.round(lastX + STEP * extra) + 700);
      this.ld.world_w = newWW; this.ld.exit_x = newWW - 400;
    }

    this.feederOrder = this.feeders.slice().sort((a, b) => a.x - b.x);
    this.currentTargetIdx = 0;

    let queue;
    if (idx === 0) {
      const base = shuffle(ALL_ANIMALS);
      for (let i = base.length; i < TARGET_N; i++) base.push(pick(base, ALL_ANIMALS));
      queue = base;
    } else {
      queue = [];
      for (let i = 0; i < TARGET_N; i++) queue.push(pick(queue, ALL_ANIMALS));
    }
    this.feederOrder.forEach((f, i) => { f.animalId = queue[i % queue.length]; });

    // Platform fitting: expand to min width, add run-up for double-animals, align feeder to right edge.
    const nOrig = this.platforms.length;
    const MIN_PLAT_W = 260, SHORT_PLAT_W = 160;
    for (const feeder of this.feeders) {
      const ox = feeder.x;
      let bestI = -1, bestDist = Infinity;
      for (let i = 0; i < nOrig; i++) {
        const plat = this.platforms[i];
        if (Math.abs(plat.y - feeder.y) < 5) {
          const d = Math.abs((plat.x + plat.w / 2) - ox);
          if (d < bestDist && d < plat.w + 50) { bestDist = d; bestI = i; }
        }
      }
      if (bestI < 0) continue;
      let plat = this.platforms[bestI];
      const minW = SHORT_ANIMALS.has(feeder.animalId) ? SHORT_PLAT_W : MIN_PLAT_W;
      if (plat.w < minW) {
        const cx = plat.x + plat.w / 2;
        plat = { x: cx - minW / 2, y: plat.y, w: minW, h: plat.h };
        this.platforms[bestI] = plat;
      }
      if (DOUBLE_ANIMALS.has(feeder.animalId)) {
        this.platforms.push({ x: plat.x - plat.w, y: plat.y, w: plat.w, h: plat.h });
        this.pstyles.push(this.pstyles[bestI]);
      }
      const halfW = ANIMAL_HALF_W[feeder.animalId] ?? 60;
      feeder.x = plat.x + plat.w - halfW;
    }

    if (idx === 0) {
      for (const [fpx, fpy, fpw, fph, fps] of [
        [2750, 580, 200, 18, 'log'], [4500, 578, 180, 18, 'rock'], [6420, 535, 180, 18, 'dirt'],
        [7430, 605, 180, 18, 'log'], [9000, 522, 200, 18, 'rock'], [10000, 590, 180, 18, 'dirt'],
        [11000, 535, 180, 18, 'log'], [12000, 578, 180, 18, 'rock'], [13620, 608, 180, 18, 'dirt'],
        [14650, 535, 200, 18, 'log'],
      ]) { this.platforms.push({ x: fpx, y: fpy, w: fpw, h: fph }); this.pstyles.push(fps); }
    }

    this.placeGroundHazards();
    if (difficulty.key === 'easy') this.ensureQuicksandInterval(Math.round(difficulty.speed * 60 * 20));

    this.coins = this.ld.coins.map(c => new Coin(c.x, c.y));
  }

  hazardType() {
    if (Math.random() < 0.15) return 'lava';
    const q = this.ld.theme === 'desert' ? 0.7 : 0.35;
    return Math.random() < q ? 'quicksand' : 'river';
  }

  addHazard(cx, htype) {
    const wide = this.difficulty.hz_wide || 0;
    let w, y, h;
    if (htype === 'quicksand') { w = 285 + wide; y = this.groundY - 8; h = 32; }
    else if (htype === 'lava') { w = 260 + wide; y = this.groundY - 8; h = 30; }
    else { w = 255 + wide; y = this.groundY - 10; h = 34; }
    this.hazards.push({ x: cx - w / 2, y, w, h });
    this.htypes.push(htype);
  }

  placeGroundHazards() {
    const MIN_OPEN = 300;
    const zones = [[0, 750]];
    for (const plat of this.platforms) zones.push([plat.x - 200, plat.x + plat.w + 320]);
    for (const f of this.feeders) zones.push([f.x - 400, f.x + 380]);
    zones.sort((a, b) => a[0] - b[0]);
    const merged = [];
    for (const z of zones) {
      if (merged.length && z[0] <= merged[merged.length - 1][1]) merged[merged.length - 1][1] = Math.max(merged[merged.length - 1][1], z[1]);
      else merged.push(z.slice());
    }
    const htype = this.hazardType();
    const limit = this.ld.world_w - 600;
    for (let i = 0; i < merged.length; i++) {
      const a = merged[i][1];
      let b = i + 1 < merged.length ? merged[i + 1][0] : limit;
      b = Math.min(b, limit);
      if (b - a < MIN_OPEN) continue;
      let x = a + 60;
      while (x + 345 <= b) {
        if (Math.random() < this.difficulty.hz_density) this.addHazard(x + 145, htype);
        x += 900 + Math.random() * 500;
      }
    }
  }

  ensureQuicksandInterval(spacing) {
    const w = 285 + (this.difficulty.hz_wide || 0);
    const zones = [[0, 900]];
    for (const plat of this.platforms) {
      const hosts = this.feeders.some(f => Math.abs(f.y - plat.y) < 8 && plat.x - 60 <= f.x && f.x <= plat.x + plat.w + 60);
      if (hosts) zones.push([plat.x - 130, plat.x + plat.w + 150]);
    }
    for (const f of this.feeders) zones.push([f.x - 200, f.x + 200]);
    const clear = cx => { const a = cx - w / 2 - 10, b = cx + w / 2 + 10; return zones.every(([z0, z1]) => b <= z0 || a >= z1); };
    const qsXs = this.hazards.filter((h, i) => this.htypes[i] === 'quicksand').map(h => h.x + h.w / 2);
    const limit = this.ld.world_w - 800;
    let x = spacing * 0.7;
    while (x < limit) {
      if (!qsXs.some(q => Math.abs(q - x) < spacing * 0.5)) {
        for (let dx = 0; dx < 1300; dx += 60) {
          let placed = false;
          for (const cand of [x + dx, x - dx]) {
            if (cand > 900 && cand < limit && clear(cand)) { this.addHazard(cand, 'quicksand'); qsXs.push(cand); placed = true; break; }
          }
          if (placed) break;
        }
      }
      x += spacing;
    }
  }

  extendLevel(n = 5) {
    const STEP = 900;
    let lastX = this.feeders.length ? Math.max(...this.feeders.map(f => f.x)) : 200;
    const tail = this.feederOrder.slice(-2).map(f => f.animalId);
    const hzChance = this.difficulty.hz_density;
    const newFeeders = [];
    for (let i = 0; i < n; i++) {
      const x = lastX + STEP * (i + 1);
      const y = i % 2 === 0 ? 610 : 570;
      this.platforms.push({ x: x - 130, y, w: 260, h: 18 });
      this.pstyles.push(['dirt', 'rock', 'log'][i % 3]);
      this._segCount++;
      if (this.difficulty.key === 'easy' && this._segCount % 4 === 2) this.addHazard(x + 450, 'quicksand');
      else if (Math.random() < hzChance) this.addHazard(x + 450, this.hazardType());
      const forbidden = new Set(tail.slice(-2));
      const opts = ALL_ANIMALS.filter(a => !forbidden.has(a));
      const animal = opts.length ? opts[Math.floor(Math.random() * opts.length)] : ALL_ANIMALS[Math.floor(Math.random() * ALL_ANIMALS.length)];
      tail.push(animal);
      const f = new FeedingStation(x, y, animal);
      this.feeders.push(f); newFeeders.push(f);
    }
    this.feederOrder = this.feederOrder.concat(newFeeders.sort((a, b) => a.x - b.x));
    this.ld.world_w = Math.max(this.ld.world_w, Math.round(lastX + STEP * n) + 700);
  }
}
