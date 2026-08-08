// Ported 1:1 from game.py's constants section.
export const SCREEN_W = 480, SCREEN_H = 854;
export const GRAVITY = 0.55;
export const JUMP_VEL = -13.5;
export const SUPER_JUMP_VEL = -20.25;
export const PLAYER_SPEED = 3.2;
export const FEEDER_DIST = 52;
export const FEED_FRAMES = 84;
export const DEATH_FRAMES = 75;
export const INVINC_FRAMES = 120;

export const COLORS = {
  sky_sav: '#ffc864', sky_jun: '#3c8c32', sky_saf: '#8cc8e6',
  horizon: '#e6a03c', ground: '#6e461e', grass: '#50a032',
  dirt: '#8b5a2b', rock: '#6e645a', log_c: '#8c5a32', ice_c: '#b4dcf0',
  water: '#4080c8', pit: '#140e08',
  score_txt: '#fff064', white: '#ffffff', black: '#000000',
};

function P(x, y, w, h, style) { return { x, y, w: w * 2, h, style }; }
function F(x, y, animal) { return { x, y, animal }; }
function CN(x, y) { return { x, y }; }

export const GROUND_Y = 670;

export const LEVELS = [
  { // Level 1: Savannah
    name: 'סוואנה', theme: 'savannah', world_w: 18000, ground_y: 700, spawn_x: 60,
    platforms: [
      P(2200, 615, 130, 18, 'dirt'), P(3050, 555, 130, 18, 'rock'), P(3900, 498, 130, 18, 'dirt'),
      P(5000, 630, 130, 18, 'rock'), P(5900, 568, 130, 18, 'dirt'), P(6700, 508, 130, 18, 'rock'),
      P(7800, 625, 130, 18, 'dirt'), P(8650, 552, 130, 18, 'rock'), P(9450, 493, 130, 18, 'dirt'),
      P(10600, 615, 130, 18, 'rock'), P(11400, 558, 130, 18, 'dirt'), P(12350, 503, 130, 18, 'rock'),
      P(13050, 632, 60, 18, 'dirt'), P(13950, 568, 130, 18, 'rock'), P(15000, 513, 130, 18, 'dirt'),
      P(15850, 596, 60, 18, 'rock'), P(16750, 543, 130, 18, 'dirt'),
    ],
    feeders: [
      F(2000, 700, 'bear'), F(2330, 615, 'lion'), F(3180, 555, 'elephant'), F(4030, 498, 'giraffe'),
      F(5130, 630, 'horse'), F(6030, 568, 'parrot'), F(6830, 508, 'rooster'), F(7930, 625, 'gorilla'),
      F(8780, 552, 'penguins'), F(9580, 493, 'rabbit'), F(10730, 615, 'peacock'), F(11530, 558, 'hippo'),
      F(12480, 503, 'hedgehog'), F(13110, 632, 'leopard'), F(14080, 568, 'kangaroo'), F(15130, 513, 'flamingo'),
      F(15910, 596, 'tortoise'), F(16880, 543, 'panda'), F(17150, 700, 'squirrel'),
    ],
    coins: [
      CN(400, 580), CN(700, 580), CN(1000, 580), CN(1400, 580), CN(1700, 580),
      CN(2000, 500), CN(2300, 440), CN(2750, 400), CN(3200, 440), CN(3650, 400), CN(4100, 440),
      CN(4550, 400), CN(5000, 440), CN(5450, 400), CN(5900, 440), CN(6350, 400), CN(6800, 440),
      CN(7250, 400), CN(7700, 440), CN(8150, 400), CN(8600, 440), CN(9050, 400), CN(9500, 440),
      CN(9950, 400), CN(10400, 440), CN(10850, 400), CN(11300, 440), CN(11750, 400), CN(12200, 440),
      CN(12650, 400), CN(13100, 440), CN(13550, 400), CN(14000, 440), CN(14500, 400), CN(15000, 440),
    ],
    exit_x: 17500,
  },
  { // Level 2: Jungle
    name: "ג'ונגל", theme: 'jungle', world_w: 4200, ground_y: GROUND_Y, spawn_x: 60,
    platforms: [
      P(300, 620, 110, 18, 'log'), P(500, 580, 100, 18, 'log'), P(680, 540, 100, 18, 'log'),
      P(880, 590, 130, 18, 'rock'), P(1100, 620, 140, 18, 'dirt'), P(1330, 570, 110, 18, 'log'),
      P(1530, 520, 100, 18, 'log'), P(1740, 580, 130, 18, 'rock'), P(1980, 620, 140, 18, 'dirt'),
      P(2220, 560, 110, 18, 'log'), P(2420, 610, 130, 18, 'rock'), P(2640, 570, 120, 18, 'log'),
      P(2860, 600, 140, 18, 'dirt'), P(3100, 560, 120, 18, 'log'), P(3320, 600, 130, 18, 'rock'),
      P(3550, 580, 140, 18, 'dirt'), P(3790, 610, 140, 18, 'rock'),
    ],
    feeders: [
      F(350, 620, 'horse'), F(940, 590, 'parrot'), F(1590, 520, 'gorilla'), F(3160, 560, 'rooster'),
    ],
    coins: [
      CN(150, 490), CN(380, 430), CN(560, 390), CN(740, 350), CN(970, 490), CN(1390, 380),
      CN(1590, 340), CN(2050, 490), CN(2280, 360), CN(3200, 490), CN(3860, 490),
    ],
    exit_x: 4100,
  },
  { // Level 3: Safari
    name: 'ספארי', theme: 'safari', world_w: 5800, ground_y: GROUND_Y, spawn_x: 60,
    platforms: [
      P(280, 620, 100, 18, 'ice'), P(480, 560, 90, 18, 'rock'), P(700, 510, 90, 18, 'ice'),
      P(920, 560, 110, 18, 'rock'), P(1160, 520, 100, 18, 'ice'), P(1640, 520, 90, 18, 'ice'),
      P(1880, 570, 110, 18, 'rock'), P(2150, 520, 100, 18, 'ice'), P(2400, 570, 110, 18, 'dirt'),
      P(2660, 520, 100, 18, 'rock'), P(2920, 560, 110, 18, 'ice'), P(3200, 520, 100, 18, 'rock'),
      P(3460, 560, 110, 18, 'dirt'), P(3740, 510, 100, 18, 'ice'), P(4020, 560, 110, 18, 'rock'),
      P(4310, 520, 100, 18, 'ice'), P(4590, 560, 110, 18, 'dirt'), P(4880, 510, 100, 18, 'ice'),
      P(5160, 560, 110, 18, 'rock'), P(5430, 580, 130, 18, 'dirt'),
    ],
    feeders: [
      F(330, 620, 'lion'), F(1460, GROUND_Y, 'bear'), F(2210, 520, 'peacock'),
      F(3800, 510, 'leopard'), F(5220, 560, 'hedgehog'),
    ],
    coins: [
      CN(120, 490), CN(530, 370), CN(750, 320), CN(1000, 490), CN(1210, 330), CN(1700, 330),
      CN(2200, 330), CN(2700, 380), CN(3000, 490), CN(3260, 330), CN(4000, 490), CN(4400, 330), CN(5000, 490),
    ],
    exit_x: 5700,
  },
  { // Level 4: Desert
    name: 'דיונות המדבר', theme: 'desert', world_w: 6200, ground_y: GROUND_Y, spawn_x: 60,
    platforms: [
      P(300, 620, 100, 18, 'rock'), P(560, 570, 100, 18, 'dirt'), P(830, 520, 100, 18, 'rock'),
      P(1120, 570, 110, 18, 'dirt'), P(1420, 620, 110, 18, 'rock'), P(1900, 570, 110, 18, 'dirt'),
      P(2200, 520, 100, 18, 'rock'), P(2500, 570, 110, 18, 'dirt'), P(2820, 620, 110, 18, 'rock'),
      P(3150, 570, 100, 18, 'dirt'), P(3480, 520, 110, 18, 'rock'), P(3820, 570, 110, 18, 'dirt'),
      P(4160, 620, 110, 18, 'rock'), P(4500, 570, 100, 18, 'dirt'), P(4840, 520, 110, 18, 'rock'),
      P(5180, 570, 110, 18, 'dirt'), P(5520, 620, 110, 18, 'rock'),
    ],
    feeders: [
      F(360, 620, 'lion'), F(1180, 570, 'goat'), F(1700, GROUND_Y, 'tortoise'), F(2560, 570, 'ostrich'),
      F(3540, 520, 'hedgehog'), F(4560, 570, 'zebra'), F(5580, 620, 'boar'),
    ],
    coins: [
      CN(150, 490), CN(430, 430), CN(700, 380), CN(980, 430), CN(1280, 380), CN(1650, 490),
      CN(2060, 380), CN(2360, 330), CN(2680, 380), CN(3000, 490), CN(3320, 380), CN(3660, 330),
      CN(4000, 380), CN(4330, 490), CN(4670, 330), CN(5020, 380), CN(5360, 490),
    ],
    exit_x: 6100,
  },
];

export const DIFFICULTIES = [
  { key: 'easy', name: 'קל', level_idx: 0, subtitle: 'הסוואנה', speed: 3.4, hz_density: 0.20, hz_wide: 0, color: '#5ac85a' },
  { key: 'medium', name: 'בינוני', level_idx: 1, subtitle: "הג'ונגל", speed: 4.6, hz_density: 0.42, hz_wide: 0, color: '#f0c83c' },
  { key: 'hard', name: 'קשה', level_idx: 2, subtitle: 'הספארי', speed: 6.0, hz_density: 0.64, hz_wide: 24, color: '#f08232' },
  { key: 'impossible', name: 'בלתי אפשרי', level_idx: 3, subtitle: 'המדבר', speed: 7.4, hz_density: 0.88, hz_wide: 50, color: '#c65cff' },
];
export const DIFF_BY_KEY = Object.fromEntries(DIFFICULTIES.map(d => [d.key, d]));

// Big animals get drawn 2x larger at feeders (matches _BIG_ANIMALS in game.py)
export const BIG_ANIMALS = new Set(['elephant', 'leopard', 'lion', 'giraffe', 'peacock', 'bear', 'hippo',
  'horse', 'kangaroo', 'gorilla', 'zebra', 'ostrich', 'panda', 'babboon', 'cow', 'deer', 'eagle', 'fox',
  'hamster', 'panther', 'owl', 'koala']);

// Display base heights (px at scale 1.0) — mirrors each _get_X_frames(base_h) call in game.py
export const ANIMAL_BASE_H = {
  lion: 117, elephant: 156, giraffe: 124, horse: 156, parrot: 190, rooster: 120, penguins: 180,
  rabbit: 179, bear: 144, peacock: 102, hippo: 120, hedgehog: 114, kangaroo: 150, flamingo: 240,
  tortoise: 179, leopard: 150, gorilla: 120, zebra: 124, boar: 180, ostrich: 156, panda: 115, goat: 159,
  babboon: 150, cow: 128, deer: 124, eagle: 95, fox: 104, hamster: 112, panther: 135, owl: 92, koala: 109, squirrel: 110,
};

// Per-animal vertical nudge (px) so feet land on the surface; fedDy overrides
// dy specifically for the fed pose when its art doesn't share the same
// baseline as the walk frames (mirrors dy=/fed_dy= in game.py).
export const ANIMAL_DY = {
  bear: 7, leopard: 4, gorilla: 5,
};
export const ANIMAL_FED_DY = {
};

// Per-animal walk-cycle frame interval in ms — mirrors each draw_X's ms=
// argument to _make_animal_draw in game.py (default 200 there too).
export const ANIMAL_MS = {
  lion: 200, elephant: 220, giraffe: 280, horse: 100, parrot: 200, rooster: 200, penguins: 140,
  rabbit: 300, bear: 300, peacock: 280, hippo: 200, hedgehog: 250, kangaroo: 300, flamingo: 280,
  tortoise: 400, leopard: 250, gorilla: 280, zebra: 250, boar: 220, ostrich: 200, panda: 200, goat: 250,
  babboon: 250, cow: 250, deer: 250, eagle: 250, fox: 250, hamster: 250, panther: 250, owl: 250, koala: 250, squirrel: 250,
};

// Sprite file sets per animal — {frames:[...], fed: '...'} — relative to assets/animals/<name>/
export const ANIMAL_SPRITES = {
  lion: { frames: ['leo-w1.png', 'leo-w2.png', 'leo-w1.png', 'leo-w2.png', 'leo-w3.png', 'leo-w1.png', 'leo-w2.png'], fed: 'leo-fed.png' },
  elephant: { frames: ['elo01.png', 'elo02.png', 'elo03.png', 'elo04.png'], fed: 'elo-fed.png' },
  giraffe: { frames: ['gir001.png', 'gir002.png'], fed: 'gir003.png' },
  horse: { frames: ['horsey0001.png', 'horsey0002.png', 'horsey0003.png'], fed: 'horse-fed.png' },
  parrot: { sheet: 'parrot_sheet.png', cells: 4 },
  // The sheet's 4 ducks aren't evenly spaced (measured gaps: 122-400, 493-771,
  // 832-1110, 1157-1437 of 1536px), so slicing into equal quarters cuts each
  // frame at a different point relative to its own body and makes the duck
  // visibly shift/jitter every animation tick. Explicit per-frame column
  // ranges (each duck's measured span plus a few px of padding) fix that.
  rooster: { sheet: 'duck_sheet.png', cols: [[107, 415], [478, 786], [817, 1125], [1142, 1452]], dir: 'duck' },
  penguins: { sheet: 'penguins_sheet.png', cells: 5, flip: true },
  rabbit: { frames: ['rab22.png', 'rab33.png'], fed: 'rab44fed.png' },
  bear: { frames: ['bearc2.png', 'bearc4.png', 'bearc3.png'], fed: 'bearc1.png' },
  // no dedicated fed art — walking cycles all 4, "fed" just holds the last one
  peacock: { frames: ['peacock100.png', 'peacock101.png', 'peacock102.png', 'peacock103.png'] },
  hippo: { frames: ['e1.png', 'hh2.png', 'hh3.png'], fed: 'hipfed.png' },
  // no dedicated fed art — walking cycles all 3, "fed" just holds the last one
  hedgehog: { frames: ['hed1.png', 'hed2.png', 'hed3.png'] },
  kangaroo: { frames: ['kanga001.png', 'kanga002.png'], fed: 'kanga-fed.png' },
  flamingo: { frames: ['flam3.png', 'flam4.png', 'flam2.png'], fed: 'flam.png' },
  tortoise: { frames: ['tortoise002.png', 'tortoise001.png'], fed: 'tortoise003.png', flip: true },
  leopard: { sheet: 'leopard_sheet.png', cells: 3, fed: 'leopard-fed.png' },
  gorilla: { frames: ['gori01.png', 'gori04.png', 'gori02.png'], fed: 'gori03.png' },
  zebra: { frames: ['zebra001.png', 'zebra2.png'], fed: 'zerba-fed.png' },
  boar: { frames: ['boar1.png', 'boar2.png', 'boar4.png'], fed: 'boar-fed.png' },
  ostrich: { frames: ['ost3.png', 'ost2.png', 'ost1.png'], fed: 'ostrich-fed.png' },
  panda: { frames: ['panda1.png'], fed: 'pandafed.png' },
  goat: { frames: ['goat001.png', 'goat002.png'], fed: 'goatfed.png' },
  babboon: { frames: ['babboon1.png', 'babboon2.png'], fed: 'babboon-fed.png' },
  cow: { frames: ['cow1.png', 'cow2.png'], fed: 'cow-fed.png' },
  deer: { frames: ['deer1.png', 'deer2.png'], fed: 'deer-fed.png' },
  eagle: { frames: ['eagle1.png', 'eagle2.png'], fed: 'eagle-fed.png' },
  fox: { frames: ['fox1.png', 'fox2.png', 'fox3.png'], fed: 'fox-fed.png' },
  hamster: { frames: ['hamster1.png', 'hamster2.png'], fed: 'hamster-fed.png' },
  panther: { frames: ['panther1.png', 'panther2.png'], fed: 'panther-fed.png' },
  owl: { frames: ['owl1.png'], fed: 'owl-fed.png' },
  koala: { frames: ['koala1.png', 'koala2.png'], fed: 'koala-fed.png' },
  squirrel: { frames: ['squirrel1.png', 'squirrel2.png'], fed: 'squirrel-fed.png' },
};

export const ANIMAL_NAMES_HE = {
  lion: 'אריה', elephant: 'פיל', giraffe: "ג'ירפה", horse: 'סוס', parrot: 'תוכי', rooster: 'תרנגול',
  penguins: 'פינגווינים', rabbit: 'ארנב', bear: 'דוב', peacock: 'טווס', hippo: 'היפופוטם',
  hedgehog: 'קיפוד', kangaroo: 'קנגורו', flamingo: 'פלמינגו', tortoise: 'צב', leopard: 'נמר',
  gorilla: 'גורילה', zebra: 'זברה', boar: 'חזיר בר', ostrich: 'יען', panda: 'פנדה', goat: 'עז',
  babboon: 'בבון', cow: 'פרה', deer: 'צבי', eagle: 'נשר', fox: 'שועל', hamster: 'אוגר',
  panther: 'פנתר', owl: 'ינשוף', koala: 'קואלה', squirrel: 'סנאי',
};
