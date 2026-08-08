import { SCREEN_W, SCREEN_H, DIFFICULTIES, DIFF_BY_KEY, LEVELS, ANIMAL_BASE_H, ANIMAL_MS, ANIMAL_DY, ANIMAL_FED_DY, ANIMAL_SPRITES, BIG_ANIMALS, ANIMAL_NAMES_HE } from './constants.js';
import { Player, FeedingStation } from './entities.js';
import { LevelState } from './level.js';
import * as R from './render.js';
import { pixelText, textWidth, isHebrewText, loadFonts } from './text.js';
import { SFX, dangerLoop, menuMusic, levelMusic } from './audio.js';
import { boardAlltime, boardToday, qualifiesForBoard, saveScore, todayStr } from './scores.js';
import { getAnimalSprite, img, autocropImg } from './assets.js';
import { loadPlayerSprites, drawPlayer } from './player_sprite.js';

const S = { MENU: 'menu', DIFFSELECT: 'diffselect', PLAYING: 'play', SETTINGS: 'settings', INTRO: 'intro', RESULTS: 'results', HIGHSCORES: 'highscores' };

function rectHit(x, y, r) { return x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h; }
function circHit(x, y, cx, cy, r) { return Math.hypot(x - cx, y - cy) < r; }

export class Game {
  constructor(ctx) {
    this.ctx = ctx;
    this.tick = 0;
    this.state = S.MENU;
    this.prevState = S.MENU;
    this.musicMuted = true;
    this.sfxMuted = false;
    this.menuEnterTick = 0;
    this.score = 0;
    this.difficulty = DIFFICULTIES[0];
    this.dangerOn = false;
    this.lastSpaceMs = 0;
    this.hsTab = 0; this.hsScope = 'today';
    this.hoverPos = null;
    this.uiImgs = {};
    this.animalSprites = {};
    this._menuMusicPlaying = false;
    this._activeLevelIdx = null;
  }

  async preload(onProgress = () => {}) {
    await loadFonts();
    await loadPlayerSprites();
    const uiFiles = {
      home_bg: 'assets/animals/ui/home_bg.png',
      logo: 'assets/animals/ui/logo-h.png',
      nickname: 'assets/animals/misc/nickname.png',
      emojis: 'assets/animals/misc/emojis.png',
      coin: 'assets/animals/ui/coin.png',
      rocketcoin: 'assets/animals/ui/rocketcoin.png',
      burgercoin: 'assets/animals/ui/burgercoin.png',
      cointime: 'assets/animals/ui/cointime.png',
      exit_sign: 'assets/animals/ui/exit_sign.png',
      start_sign: 'assets/animals/ui/start_sign.png',
      scores_sign: 'assets/animals/ui/scores_sign.png',
      back_sign: 'assets/animals/ui/back_sign.png',
      settings_icon: 'assets/animals/ui/settings_icon.png',
      music_on: 'assets/animals/ui/music_on.png',
      music_off: 'assets/animals/ui/music_off.png',
      save_sign: 'assets/animals/ui/save_sign.png',
      cancel_sign: 'assets/animals/ui/cancel_sign.png',
      playagain_sign: 'assets/animals/ui/playagain_sign.png',
      mainmenu_sign: 'assets/animals/ui/mainmenu_sign.png',
      tabs_today: 'assets/animals/ui/tabs_today.png',
      tabs_alltime: 'assets/animals/ui/tabs_alltime.png',
      difftabs: 'assets/animals/ui/difftabs.png',
      cover1: 'assets/animals/cover/cover1.png',
      cover2: 'assets/animals/cover/cover2.png',
      cover3: 'assets/animals/cover/cover3.png',
      cover4: 'assets/animals/cover/cover4.png',
      bowl_empty: 'assets/animals/bowls/bowl-empty.png',
      bowl_full_0: 'assets/animals/bowls/bowl-1.png',
      bowl_full_1: 'assets/animals/bowls/bowl-2.png',
      bowl_full_2: 'assets/animals/bowls/Bowl-3.png',
      bowl_full_3: 'assets/animals/bowls/bowl-4.png',
      bowl_full_4: 'assets/animals/bowls/bowl-5.png',
    };
    const total = 2 + Object.keys(uiFiles).length + Object.keys(ANIMAL_SPRITES).length;
    let done = 2; onProgress(done / total);   // fonts + player sprites already loaded
    for (const [k, v] of Object.entries(uiFiles)) {
      try { this.uiImgs[k] = await img(v); } catch (e) { this.uiImgs[k] = null; }
      done++; onProgress(done / total);
    }
    if (this.uiImgs.logo) this.uiImgs.logo = autocropImg(this.uiImgs.logo); // strip its large transparent margins
    if (this.uiImgs.start_sign) this.uiImgs.start_sign = autocropImg(this.uiImgs.start_sign);
    if (this.uiImgs.scores_sign) this.uiImgs.scores_sign = autocropImg(this.uiImgs.scores_sign);
    if (this.uiImgs.back_sign) this.uiImgs.back_sign = autocropImg(this.uiImgs.back_sign);
    if (this.uiImgs.music_on) this.uiImgs.music_on = autocropImg(this.uiImgs.music_on);
    if (this.uiImgs.music_off) this.uiImgs.music_off = autocropImg(this.uiImgs.music_off);
    if (this.uiImgs.save_sign) this.uiImgs.save_sign = autocropImg(this.uiImgs.save_sign);
    if (this.uiImgs.cancel_sign) this.uiImgs.cancel_sign = autocropImg(this.uiImgs.cancel_sign);
    if (this.uiImgs.playagain_sign) this.uiImgs.playagain_sign = autocropImg(this.uiImgs.playagain_sign);
    if (this.uiImgs.mainmenu_sign) this.uiImgs.mainmenu_sign = autocropImg(this.uiImgs.mainmenu_sign);
    this._prepNicknameSign();
    this._prepEmojiCells();
    for (const name of Object.keys(ANIMAL_SPRITES)) {
      this.animalSprites[name] = getAnimalSprite(name, ANIMAL_SPRITES[name]);
    }
    // prefetch all animal frame sets so first appearance never pops in blank
    await Promise.all(Object.entries(this.animalSprites).map(([name, spr]) =>
      spr.getFrames(ANIMAL_BASE_H[name] || 120)
        .then(r => { done++; onProgress(done / total); return r; })
        .catch(() => { done++; onProgress(done / total); return null; })));

    this._loadLevel(0);
    onProgress(1);
  }

  _prepNicknameSign() {
    const raw = this.uiImgs.nickname;
    if (!raw) return;
    const c = document.createElement('canvas');
    c.width = 1406; c.height = 481;
    c.getContext('2d').drawImage(raw, 67, 261, 1406, 481, 0, 0, 1406, 481);
    this.nicknameSign = c;
  }

  _prepEmojiCells() {
    const raw = this.uiImgs.emojis;
    this.emojiCells = [];
    if (!raw) return;
    const cw = Math.floor(raw.width / 5), ch = Math.floor(raw.height / 2);
    // Sheet order (measured): 0 leopard, 1 bear, 2 wolf, 3 fox, 4 deer,
    // 5 panda, 6 lion, 7 elephant, 8 tiger, 9 koala.
    // The sheet isn't perfectly grid-aligned: fox's and tiger's naive
    // equal-width cells each pick up a fragment of the NEXT animal (deer's
    // antler, koala's ear) bleeding in on the right edge — trim them before
    // autocropping so only each animal's own face is measured (the reclaimed
    // fragments are handed back to their real owners via PRE_CROP_X0 below).
    const PRE_CROP_X1 = { 3: 250, 8: 275 };
    // Deer's LEFT antler and koala's LEFT ear both actually live outside
    // their nominal cell (in what looked like the previous animal's space) —
    // extend the slice this far left to reclaim them instead of cropping
    // them off entirely.
    const PRE_CROP_X0 = { 4: 60, 9: 70 };
    // Per-animal size multiplier, hand-calibrated against the deployed art.
    const SIZE_BOOST = { 0: 0.88, 1: 0.918, 2: 0.95, 3: 0.95, 4: 0.85, 5: 0.9, 8: 0.9, 9: 0.935 };
    // Small manual nudge (px, in the final 90×90 canvas) for faces whose
    // visual "center of mass" (eyes/nose) sits off from their bbox's
    // geometric center, hand-calibrated against the deployed art. This is a
    // REQUESTED nudge — it gets clamped below so it can never push content
    // outside the canvas (a too-large nudge previously clipped koala's edge).
    const X_NUDGE = { 0: 0, 1: 1, 4: 0, 7: 2, 8: 0, 9: -1 };
    for (let row = 0; row < 2; row++) {
      for (let col = 0; col < 5; col++) {
        const idx = row * 5 + col;
        const extendLeft = PRE_CROP_X0[idx] || 0;
        const sliceX = col * cw - extendLeft;
        let sliceW = cw + extendLeft;
        if (PRE_CROP_X1[idx]) sliceW = Math.min(sliceW, PRE_CROP_X1[idx] + extendLeft);
        const slice = document.createElement('canvas');
        slice.width = sliceW; slice.height = ch;
        slice.getContext('2d').drawImage(raw, sliceX, row * ch, sliceW, ch, 0, 0, sliceW, ch);
        // Crop to the face's own content first so it's centered regardless of
        // any slack in the sheet's grid alignment, and reads bigger at a fixed size.
        const face = autocropImg(slice);
        const c = document.createElement('canvas');
        c.width = 90; c.height = 90;
        const cx = c.getContext('2d');
        const boost = SIZE_BOOST[idx] || 1;
        const scale = (90 / Math.max(face.width, face.height)) * boost;
        const w = face.width * scale, h = face.height * scale;
        const nudge = X_NUDGE[idx] || 0;
        // Clamp so the requested nudge can never push content past the
        // canvas edge and get silently clipped (bit us on koala before).
        const dx = Math.max(0, Math.min((90 - w) / 2 + nudge, 90 - w));
        const dy = Math.max(0, Math.min((90 - h) / 2, 90 - h));
        cx.drawImage(face, dx, dy, w, h);
        this.emojiCells.push(c);
      }
    }
  }

  // ── Level / game lifecycle ──────────────────────────────────────────────
  _loadLevel(idx) {
    this.level = new LevelState(idx, this.difficulty);
    this.player = new Player(this.level.ld.spawn_x, this.level.ld.ground_y);
    this.camX = 0;
    this.groundY = this.level.ld.ground_y;
    this.fedHere = 0; this.consecutiveFeeds = 0; this.maxStreak = 0;
    this.bonusMessages = []; this.popups = [];
    this.levelTimer = 99 * 60;
    this.rocketCoins = []; this.rcSpawnTimes = [75 * 60, 50 * 60, 25 * 60]; this.rcSpawned = [false, false, false];
    this.boostT = 0;
    this.fastFoodTimer = 0; this.ffT = 0;
    this.burgerCoins = []; this.bcSpawnTimes = [25 * 60, (45 + Math.random() * 20) * 60]; this.bcSpawned = [false, false];
    this.timeCoins = []; this.tcSpawnTime = (12 + Math.random() * 28) * 60; this.tcSpawned = false;
    this.timeUpExitSet = false;
    this.wadeType = null;
    if (this.dangerOn) { dangerLoop.stop(); this.dangerOn = false; }
    this.levelSpeed = this.difficulty.speed;
    this.lastSafeX = this.level.ld.spawn_x;
    this.exitSignX = this.level.ld.exit_x - 60;
    this.nextShineTick = this.tick + 180 + Math.random() * 240;
  }

  _startGame(diffKey) {
    this.difficulty = DIFF_BY_KEY[diffKey];
    this.score = 0;
    menuMusic.stop(); this._menuMusicPlaying = false;
    this._loadLevel(this.difficulty.level_idx);
    this._playLevelMusic(this.difficulty.level_idx);
    this.state = S.INTRO;
    this.introTimer = 180;
  }

  _toMenu() {
    this._stopLevelMusic();
    this.menuEnterTick = this.tick;
    this.state = S.MENU;
  }

  _playLevelMusic(idx) {
    if (this.musicMuted) return;
    if (this._menuMusicPlaying) { menuMusic.stop(); this._menuMusicPlaying = false; }
    if (this._activeLevelIdx !== null) levelMusic[this._activeLevelIdx % levelMusic.length].stop();
    levelMusic[idx % levelMusic.length].play();
    this._activeLevelIdx = idx;
  }
  _stopLevelMusic() {
    if (this._activeLevelIdx !== null) { levelMusic[this._activeLevelIdx % levelMusic.length].stop(); this._activeLevelIdx = null; }
  }
  _playSfx(key) { if (!this.sfxMuted && SFX[key]) SFX[key](); }
  _setMusicMute(muted) {
    this.musicMuted = muted;
    if (muted) { menuMusic.stop(); this._menuMusicPlaying = false; if (this._activeLevelIdx !== null) levelMusic[this._activeLevelIdx % levelMusic.length].stop(); }
    else if (this.state !== S.MENU && this._activeLevelIdx !== null) levelMusic[this._activeLevelIdx % levelMusic.length].play();
  }

  _pickCoinSpawnX(baseX) {
    const existing = [...this.rocketCoins, ...this.burgerCoins, ...this.timeCoins].filter(c => !c[2]).map(c => c[0]);
    let x = baseX;
    while (existing.some(e => Math.abs(x - e) < 90)) x += 90;
    return x;
  }

  _handleTap() {
    const p = this.player;
    if (this.state !== S.PLAYING) return;
    if (this.timeUpExitSet) return;
    if (p.state === Player.DEAD || p.state === Player.FEEDING) return;
    const now = performance.now();
    if (p.state === Player.JUMPING && !p.superJumped && !p.hopFromHazard && (now - this.lastSpaceMs) < 300) {
      p.velY = -20.25; p.superJumped = true; this._playSfx('jump');
    } else if (p.onGround) {
      p.superJumped = false; this.lastSpaceMs = now; p.jump(); this._playSfx('jump');
    }
  }

  // ── Input ────────────────────────────────────────────────────────────────
  handlePointerDown(x, y) {
    const gearX = SCREEN_W - 38, gearY = SCREEN_H - 50;
    if (this.state === S.RESULTS) { this._handleResultsClick(x, y); return; }
    if (circHit(x, y, gearX, gearY, 22)) {
      if (this.state === S.SETTINGS) this._closeSettings(); else this._openSettings();
      return;
    }
    if (this.state === S.SETTINGS) this._handleSettingsClick(x, y);
    else if (this.state === S.MENU) this._handleMenuClick(x, y);
    else if (this.state === S.DIFFSELECT) this._handleDiffselectClick(x, y);
    else if (this.state === S.HIGHSCORES) this._handleHighscoresClick(x, y);
    else this._handleTap();
  }
  handleKeyDown(e) {
    if (e.key === 'Escape') {
      if (this.state === S.SETTINGS) this._closeSettings();
      else if ([S.DIFFSELECT, S.HIGHSCORES, S.RESULTS].includes(this.state)) this._toMenu();
      return;
    }
    if (this.state === S.RESULTS) { this._handleResultsKey(e); return; }
    if (this.state === S.MENU && e.key === ' ') { this.state = S.DIFFSELECT; return; }
    if (this.state === S.DIFFSELECT && ['1', '2', '3', '4'].includes(e.key)) {
      this._startGame(DIFFICULTIES[Number(e.key) - 1].key); return;
    }
    if (this.state === S.HIGHSCORES && e.key === ' ') { this._toMenu(); return; }
    if (e.key === ' ' && ![S.SETTINGS, S.MENU, S.DIFFSELECT].includes(this.state)) this._handleTap();
  }
  handleKeyUp() {}

  _openSettings() { this.prevState = this.state !== S.SETTINGS ? this.state : this.prevState; this.state = S.SETTINGS; }
  _closeSettings() { this.state = this.prevState; }

  // ── Main loop ────────────────────────────────────────────────────────────
  step(dtMs) {
    this.tick += 1;
    this.msElapsed = (this.msElapsed || 0) + dtMs;
    if (this.state === S.PLAYING) this._updatePlaying();
    else if (this.state === S.INTRO) { this.introTimer -= 1; if (this.introTimer <= 0) this.state = S.PLAYING; }

    const ctx = this.ctx;
    ctx.clearRect(0, 0, SCREEN_W, SCREEN_H);
    const base = this.state === S.SETTINGS ? this.prevState : this.state;
    if (this.state === S.RESULTS) this._renderResults();
    else if (base === S.HIGHSCORES) this._renderHighscores();
    else if (base === S.DIFFSELECT) this._renderDiffselect();
    else if (base === S.MENU) this._renderMenu();
    else if (base === S.INTRO) this._renderIntro();
    else if (base === S.PLAYING) { this._renderWorld(); this._renderHud(); this._renderTapButton(); }

    if (this.state !== S.RESULTS) {
      if (this.state === S.SETTINGS) this._renderSettings();
      this._renderSettingsBtn();
    }
  }

  // ── Playing update ──────────────────────────────────────────────────────
  _updatePlaying() {
    const p = this.player, lvl = this.level, ld = lvl.ld;
    p.levelSpeed = this.levelSpeed;
    p.update(lvl.platforms, this.groundY);

    if (p.state === Player.FEEDING && p.currentFeeder) {
      const ffSpeed = this.fastFoodTimer > 0 ? 4 : 1;
      const done = p.currentFeeder.tickFeed(ffSpeed);
      if (done) {
        this._playSfx('eat');
        p.duckTimer = 6;
        this.fedHere += 1;
        this.score += 500;
        const f = p.currentFeeder;
        this.popups.push([f.x, f.y - 130, '+500', 55, '#78ff8c']);
        this.consecutiveFeeds += 1;
        if (this.consecutiveFeeds > this.maxStreak) this.maxStreak = this.consecutiveFeeds;
        if (this.consecutiveFeeds >= 10 && this.consecutiveFeeds % 5 === 0) {
          this.score += 2000;
          this.bonusMessages.push([`${this.consecutiveFeeds} ברצף! +2000`, 180, '#ffdc32']);
        }
        else if (this.consecutiveFeeds === 5) { this.score += 500; this.bonusMessages.push(['5 ברצף! +500', 150, '#64ff78']); }
        else if (this.consecutiveFeeds === 3) { this.score += 100; this.bonusMessages.push(['3 ברצף! +100', 150, '#64ff78']); }
        p.finishFeed();
      }
    }

    if (p.state !== Player.DEAD && p.state !== Player.FEEDING) {
      const pr = p.rect();
      for (const f of lvl.feeders) {
        if (f.state === FeedingStation.PENDING && p.onGround && Math.abs(f.x - p.x) < 200 && overlap(pr, f.bowlRect())) {
          p.startFeed(f); break;
        }
      }
    }

    const fo = lvl.feederOrder;
    if (lvl.currentTargetIdx < fo.length) {
      const tf = fo[lvl.currentTargetIdx];
      if (tf.state === FeedingStation.PENDING && p.x > tf.x + 600) { tf.state = FeedingStation.MISSED; this.consecutiveFeeds = 0; }
    }
    while (lvl.currentTargetIdx < fo.length && [FeedingStation.FED, FeedingStation.MISSED].includes(fo[lvl.currentTargetIdx].state)) lvl.currentTargetIdx++;

    if (p.needsRespawn) { p.respawn(this.lastSafeX, this.groundY); this.camX = Math.max(0, this.lastSafeX - SCREEN_W * 0.28); }

    let slowType = null;
    if (p.onGround || p.hopFromHazard) {
      const pr = p.rect();
      for (let i = 0; i < lvl.hazards.length; i++) if (overlap(pr, lvl.hazards[i])) { slowType = lvl.htypes[i]; break; }
    }
    p.hazardSlow = { null: 1.0, river: 0.4, quicksand: 0.25, lava: 0.2 }[slowType ?? 'null'];
    this.wadeType = slowType;
    if (slowType && !this.sfxMuted) { if (!this.dangerOn) { dangerLoop.start(); this.dangerOn = true; } }
    else if (this.dangerOn) { dangerLoop.stop(); this.dangerOn = false; }

    if (p.onGround && p.state !== Player.DEAD) this.lastSafeX = p.x;

    if (p.state !== Player.FEEDING) {
      const target = Math.max(0, Math.min(p.x - SCREEN_W * 0.28, ld.world_w - SCREEN_W));
      this.camX += (target - this.camX) * 0.10;
    }

    for (const f of lvl.feeders) if (Math.abs(f.x - p.x) < 600) f.updateParticles();

    if (this.tick >= this.nextShineTick) {
      for (const c of lvl.coins) c.shining = false;
      const avail = lvl.coins.filter(c => !c.collected);
      if (avail.length) { const chosen = avail[Math.floor(Math.random() * avail.length)]; chosen.shining = true; chosen.shineEndTick = this.tick + 45; }
      this.nextShineTick = this.tick + 180 + Math.random() * 240;
    } else {
      for (const c of lvl.coins) if (c.shining && this.tick >= c.shineEndTick) c.shining = false;
    }

    const pr = p.rect();
    for (const coin of lvl.coins) {
      if (!coin.collected && overlap(pr, coin.rect())) { coin.collected = true; this.score += 100; this.popups.push([coin.x, coin.y - 24, '+100', 40, '#ffe664']); this._playSfx('coin'); }
    }

    this.levelTimer -= 1;
    if (this.levelTimer <= 0) {
      this.levelTimer = 0;
      if (!this.timeUpExitSet) {
        this.timeUpExitSet = true;
        for (const f of lvl.feeders) if (f.state === FeedingStation.PENDING && f.x > p.x) f.state = FeedingStation.MISSED;
        this.exitSignX = p.x + 768;
        ld.exit_x = this.exitSignX + 60;
      }
    }
    if (this.levelTimer === 0 && this.timeUpExitSet && p.x >= ld.exit_x) {
      if (this.dangerOn) { dangerLoop.stop(); this.dangerOn = false; }
      this._stopLevelMusic();
      this.resultScore = this.score;
      this.resultDiff = this.difficulty.key;
      this._goToResults();
    }

    if (this.fastFoodTimer > 0) this.fastFoodTimer -= 1;
    this.ffT = this.fastFoodTimer > 0 ? Math.min(1, this.ffT + 0.07) : Math.max(0, this.ffT - 0.055);
    if (p.speedBoostTimer > 0) p.speedBoostTimer -= 1;
    this.boostT = p.speedBoostTimer > 0 ? Math.min(1, this.boostT + 0.07) : Math.max(0, this.boostT - 0.055);

    this.rcSpawnTimes.forEach((st, i) => {
      if (!this.rcSpawned[i] && this.levelTimer <= st && p.speedBoostTimer === 0) {
        this.rocketCoins.push([this._pickCoinSpawnX(p.x + 320), this.groundY - 180, false]);
        this.rcSpawned[i] = true;
      }
    });
    for (const rc of this.rocketCoins) {
      if (!rc[2] && overlap(p.rect(), { x: rc[0] - 30, y: rc[1] - 30, w: 60, h: 60 })) {
        rc[2] = true; p.speedBoostTimer = 10 * 60;
        this.popups.push([rc[0], rc[1] - 36, 'מהירות x2!', 60, '#ffb43c']);
        this.bonusMessages.push(['מצב טיל! רצים מהר x2', 200, '#ffbe46']);
        this._playSfx('coin');
      }
    }
    this.bcSpawnTimes.forEach((st, i) => {
      if (!this.bcSpawned[i] && this.levelTimer <= st && this.fastFoodTimer === 0) {
        this.burgerCoins.push([this._pickCoinSpawnX(p.x + 320), this.groundY - 180, false]);
        this.bcSpawned[i] = true;
      }
    });
    for (const bc of this.burgerCoins) {
      if (!bc[2] && overlap(p.rect(), { x: bc[0] - 30, y: bc[1] - 30, w: 60, h: 60 })) {
        bc[2] = true; this.fastFoodTimer = 25 * 60;
        this.popups.push([bc[0], bc[1] - 36, 'מזון מהיר!', 60, '#ff78d2']);
        this.bonusMessages.push(['מזון מהיר! מאכילים מהר x4', 200, '#ff8cdc']);
        this._playSfx('coin');
      }
    }
    if (!this.tcSpawned && this.levelTimer <= this.tcSpawnTime) {
      this.timeCoins.push([this._pickCoinSpawnX(p.x + 320), this.groundY - 180, false]);
      this.tcSpawned = true;
    }
    for (const tc of this.timeCoins) {
      if (!tc[2] && overlap(p.rect(), { x: tc[0] - 30, y: tc[1] - 30, w: 60, h: 60 })) {
        tc[2] = true; this.levelTimer += 25 * 60;
        this.popups.push([tc[0], tc[1] - 36, '+25s', 60, '#8cffa0']);
        this.bonusMessages.push(['בונוס זמן! +25 שניות', 200, '#96ffaa']);
        this._playSfx('coin');
      }
    }

    if (lvl.feederOrder.length && p.x + 2500 > lvl.feederOrder[lvl.feederOrder.length - 1].x) lvl.extendLevel(5);

    this.popups = this.popups.map(pu => [pu[0], pu[1] - 0.6, pu[2], pu[3] - 1, pu[4]]).filter(pu => pu[3] > 0);
  }

  // ── World render ─────────────────────────────────────────────────────────
  _renderWorld() {
    const ctx = this.ctx, lvl = this.level, p = this.player;
    R.drawBackground(ctx, lvl.ld.theme, this.camX, this.tick, this.groundY);
    if (this.boostT > 0) { ctx.fillStyle = `rgba(15,10,40,${0.9 * this.boostT})`; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H); }
    if (this.ffT > 0) { ctx.fillStyle = `rgba(255,80,160,${0.6 * this.ffT})`; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H); }
    R.drawGround(ctx, lvl.ld.theme, this.groundY);
    for (let i = 0; i < lvl.platforms.length; i++) R.drawPlatform(ctx, lvl.platforms[i], lvl.pstyles[i], this.camX);
    for (const coin of lvl.coins) R.drawCoin(ctx, coin, this.camX, this.tick, this.uiImgs.coin);
    for (const rc of this.rocketCoins) if (!rc[2]) R.drawPowerCoin(ctx, rc[0], rc[1], '#c88c00', this.camX, this.tick, this.uiImgs.rocketcoin);
    for (const bc of this.burgerCoins) if (!bc[2]) R.drawPowerCoin(ctx, bc[0], bc[1], '#ff9632', this.camX, this.tick, this.uiImgs.burgercoin);
    for (const tc of this.timeCoins) if (!tc[2]) R.drawPowerCoin(ctx, tc[0], tc[1], '#64c864', this.camX, this.tick, this.uiImgs.cointime);

    for (const f of lvl.feeders) {
      const sx = f.x - this.camX;
      if (sx < -200 || sx > SCREEN_W + 200) continue;
      this._drawAnimal(f.animalId, sx, f.y + 7, f.state === FeedingStation.FED);
      for (const pt of f.particles) {
        const px = pt.x - this.camX;
        if (px >= 0 && px <= SCREEN_W) { ctx.fillStyle = pt.col; ctx.beginPath(); ctx.arc(px, pt.y, 3, 0, Math.PI * 2); ctx.fill(); }
      }
    }

    const gdy = p.y >= this.groundY - 0.5 ? 4 : 0;
    drawPlayer(ctx, p.x - this.camX, Math.round(p.y) + gdy, p.state, p.invinc, p.feedTimer, p.jumpLaunchTimer, p.landTimer, p.duckTimer, this.tick * 16.7);

    // Bowls always render on top of both the animals and the player, never covered.
    for (const f of lvl.feeders) {
      const sx = f.x - this.camX;
      if (sx < -200 || sx > SCREEN_W + 200) continue;
      const full = f.state === FeedingStation.FED;
      const bowlImg = full ? this.uiImgs[`bowl_full_${f.bowlKey}`] : this.uiImgs.bowl_empty;
      R.drawBowl(ctx, f.x, f.y, this.camX, full, '#ffb400', bowlImg);
    }

    for (let i = 0; i < lvl.hazards.length; i++) R.drawHazard(ctx, lvl.hazards[i], lvl.htypes[i], this.camX, this.tick);

    for (const pu of this.popups) {
      const [x, y, text, frames] = pu;
      const alpha = Math.min(1, frames / 20);
      ctx.globalAlpha = alpha;
      pixelText(ctx, text, x - this.camX, y, 22, pu[4], { align: 'center' });
      ctx.globalAlpha = 1;
    }

    if (this.timeUpExitSet) {
      const ex = this.exitSignX - this.camX;
      if (this.uiImgs.exit_sign) {
        const dh = 130, dw = 1110 * dh / 942;
        if (ex > -dw && ex < SCREEN_W + dw) {
          ctx.drawImage(this.uiImgs.exit_sign, 248, 40, 1110, 942, ex - dw / 2, this.groundY - dh + 10, dw, dh);
        }
      } else if (ex > -20 && ex < SCREEN_W) {
        ctx.fillStyle = '#3cb43c'; ctx.fillRect(ex - 20, this.groundY - 80, 40, 60);
        ctx.fillStyle = '#f0f0f0'; ctx.fillRect(ex - 18, this.groundY - 78, 36, 56);
        pixelText(ctx, 'EXIT', ex, this.groundY - 68, 13, '#288028', { align: 'center' });
        pixelText(ctx, '>>>', ex, this.groundY - 52, 13, '#288028', { align: 'center' });
      }
    }
  }

  // Every animal is cached at exactly one native resolution (ANIMAL_BASE_H,
  // prefetched in preload()); all draw sizes just scale that cached canvas
  // at blit time via drawImage's destination rect.
  _nativeFrames(name) {
    const sprite = this.animalSprites[name];
    if (!sprite) return null;
    return sprite._scaled.get(Math.round(ANIMAL_BASE_H[name] || 120)) || null;
  }

  // Frame index for an animal's walk cycle, timed the same way game.py does
  // it (pygame.time.get_ticks() // ms) rather than a fixed tick divisor, so
  // each species keeps its own original animation speed instead of all
  // animals sharing one (too-fast) rate.
  _walkFrameIdx(name, cached) {
    if (name === 'horse') {
      // Custom gait: 0001(100ms) → 0002(100ms) → 0003(700ms), matches draw_horse in game.py.
      const t = this.msElapsed % 900;
      return t < 100 ? 0 : t < 200 ? 1 : 2;
    }
    const hasFedFrame = !!ANIMAL_SPRITES[name]?.fed;
    const nWalk = hasFedFrame ? Math.max(1, cached.length - 1) : cached.length;
    const ms = ANIMAL_MS[name] || 200;
    return Math.floor(this.msElapsed / ms) % nWalk;
  }

  _animalDy(name, fed) {
    return fed ? (ANIMAL_FED_DY[name] ?? ANIMAL_DY[name] ?? 0) : (ANIMAL_DY[name] ?? 0);
  }

  _drawAnimal(name, sx, footY, fed) {
    const cached = this._nativeFrames(name);
    if (!cached || !cached.length) return;
    let scale = BIG_ANIMALS.has(name) ? 1.1 : 0.55;
    if (name === 'kangaroo') scale *= 1.25;
    const idx = fed ? cached.length - 1 : this._walkFrameIdx(name, cached);
    const f = cached[Math.min(idx, cached.length - 1)];
    // Tortoise's walking pose is a much wider/lower silhouette than its fed
    // pose — both share the same target HEIGHT, but the walk one's extra
    // width makes it read as noticeably bigger, so scale it down to match.
    if (!fed && name === 'tortoise') scale *= 0.62;
    const w = f.w * scale, h = f.h * scale;
    this.ctx.drawImage(f.canvas, sx - w / 2, footY - h + this._animalDy(name, fed), w, h);
  }

  // ── HUD ──────────────────────────────────────────────────────────────────
  _renderHud() {
    const ctx = this.ctx, p = this.player;
    ctx.fillStyle = 'rgba(18,16,28,0.82)';
    ctx.fillRect(0, 0, SCREEN_W, 182);
    ctx.strokeStyle = '#504666'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(0, 182); ctx.lineTo(SCREEN_W, 182); ctx.stroke();

    pixelText(ctx, 'ניקוד', SCREEN_W - 8, 6, 14, '#fff', { align: 'right' });
    pixelText(ctx, String(this.score).padStart(5, '0'), SCREEN_W - 8, 22, 18, '#fff064', { align: 'right' });
    pixelText(ctx, this.level.ld.name, SCREEN_W / 2, 6, 14, '#c8c8ff', { align: 'center' });

    this.bonusMessages = this.bonusMessages.map(m => [m[0], m[1] - 1, m[2]]).filter(m => m[1] > 1);
    const msgY = this.wadeType ? 244 : 208;
    this.bonusMessages.forEach((m, i) => {
      const size = Math.round(22 * (1 + 0.3 * Math.min(1, m[1] / 30)));
      pixelText(ctx, m[0], SCREEN_W / 2, msgY + i * 30, size, m[2], { align: 'center' });
    });

    let bx = 40;
    if (p.speedBoostTimer > 0) { this._drawBadge(bx, SCREEN_H - 96, p.speedBoostTimer, 10 * 60, '#ff9632', this.uiImgs.rocketcoin); bx += 68; }
    if (this.fastFoodTimer > 0) { this._drawBadge(bx, SCREEN_H - 96, this.fastFoodTimer, 25 * 60, '#ff46be', this.uiImgs.burgercoin); bx += 68; }

    const secs = Math.floor(this.levelTimer / 60);
    const tcol = secs <= 10 ? '#ff5050' : secs <= 30 ? '#ffdc3c' : '#fff';
    pixelText(ctx, String(secs), SCREEN_W / 2, 27, 26, tcol, { align: 'center' });

    const streakCol = this.consecutiveFeeds >= 3 ? '#ffdc32' : '#fff';
    pixelText(ctx, `האכלת: ${this.fedHere}   רצף: ${this.consecutiveFeeds}`, SCREEN_W / 2, 52, 13, streakCol, { align: 'center' });

    if (this.wadeType) {
      const txt = { quicksand: 'חול טובעני!!!', lava: 'הרצפה היא לבה!!!' }[this.wadeType] || 'נהר!!!';
      const col = Math.floor(this.tick / 8) % 2 === 0 ? '#ff3c28' : '#ffd228';
      const size = 24 + Math.round(3 * Math.sin(this.tick * 0.3));
      pixelText(ctx, txt, SCREEN_W / 2, 208, size, col, { align: 'center' });
    }
    if (this.timeUpExitSet) {
      if (Math.floor(this.tick / 20) % 2 === 0) pixelText(ctx, 'הזמן עבר', SCREEN_W / 2, 260, 34, '#ffd228', { align: 'center' });
    }

    // animal legend
    const fo = this.level.feederOrder, cti = this.level.currentTargetIdx;
    const CELL_W = 80, CELL_H = 80, N = 5;
    const startX = (SCREEN_W - N * CELL_W) / 2, y0 = 88;
    ctx.save();
    ctx.beginPath(); ctx.rect(startX, y0, N * CELL_W, CELL_H); ctx.clip();
    for (let col = 0; col < N + 1; col++) {
      const fi = cti + col;
      if (fi >= fo.length) break;
      const f = fo[fi];
      const cx2 = startX + col * CELL_W + CELL_W / 2;
      let bcol, bord;
      if (f.state === FeedingStation.FED) { bcol = 'rgba(30,60,30,1)'; bord = '#3cd450'; }
      else if (f.state === FeedingStation.MISSED) { bcol = 'rgba(80,20,20,1)'; bord = '#dc3232'; }
      else if (fi === cti) { const pulse = Math.abs(Math.sin(this.tick * 0.08)); bcol = 'rgba(50,40,10,1)'; bord = `rgb(${180 + 75 * pulse},${140 + 60 * pulse},0)`; }
      else { bcol = 'rgba(30,30,45,1)'; bord = '#464664'; }
      ctx.fillStyle = bcol; ctx.strokeStyle = bord; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.roundRect(startX + col * CELL_W + 1, y0, CELL_W - 2, CELL_H, 5); ctx.fill(); ctx.stroke();
      this._drawAnimalLegend(f.animalId, cx2, y0 + CELL_H - 6, f.state === FeedingStation.FED);
    }
    ctx.restore();

    if (p.state === Player.FEEDING && p.feedTimer > 0) {
      const progress = 1 - p.feedTimer / 84;
      ctx.fillStyle = '#281e0a'; ctx.beginPath(); ctx.roundRect(8, 186, SCREEN_W - 16, 10, 4); ctx.fill();
      const fill = (SCREEN_W - 16) * progress;
      if (fill > 0) { ctx.fillStyle = `rgb(${60 + 195 * progress},${220 - 120 * progress},40)`; ctx.beginPath(); ctx.roundRect(8, 186, fill, 10, 4); ctx.fill(); }
      ctx.strokeStyle = '#b48c3c'; ctx.lineWidth = 2; ctx.beginPath(); ctx.roundRect(8, 186, SCREEN_W - 16, 10, 4); ctx.stroke();
    }
    pixelText(ctx, 'v1.0.0-web', SCREEN_W - 4, 175, 10, '#505070', { align: 'right' });
  }

  _drawAnimalLegend(name, cx, footY, fed) {
    const cached = this._nativeFrames(name);
    if (!cached || !cached.length) return;
    const f = fed ? cached[cached.length - 1] : cached[0];
    // Fit inside the 80px legend cell: cap height AND width (preserving aspect)
    // so wide sprites like the tortoise don't overflow the frame.
    const maxH = 74, maxW = 68;
    let h = maxH, w = f.w * h / f.h;
    if (w > maxW) { w = maxW; h = f.h * w / f.w; }
    this.ctx.drawImage(f.canvas, cx - w / 2, footY - h, w, h);
  }

  _drawBadge(cx, cy, timer, total, accent, iconImg) {
    const ctx = this.ctx;
    const r = 25;
    const secs = Math.floor(timer / 60) + 1;
    const frac = Math.max(0, Math.min(1, timer / total));
    const low = secs <= 3;
    if (low && Math.floor(this.tick / 6) % 2 === 0) accent = '#ffffff';
    ctx.fillStyle = '#100e18';
    ctx.beginPath(); ctx.arc(cx, cy, r + 3, 0, Math.PI * 2); ctx.fill();
    if (iconImg) {
      const d = 2 * r - 8;
      ctx.drawImage(iconImg, cx - d / 2, cy - d / 2, d, d);
    }
    ctx.strokeStyle = '#2e2a3a'; ctx.lineWidth = 5;
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = accent;
    ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * frac); ctx.stroke();
    pixelText(ctx, String(secs), cx, cy + r + 5, 15, accent, { align: 'center' });
  }

  _renderTapButton() {
    const ctx = this.ctx, p = this.player;
    const feedAvail = this.level.feeders.some(f => Math.abs(f.x - p.x) < 300 && f.isNear(p.x, p.y, p.onGround));
    const cx = SCREEN_W / 2, cy = SCREEN_H - 50, r = 36;
    if (feedAvail) {
      const pulse = Math.round(30 * Math.sin(this.tick * 0.18));
      ctx.fillStyle = `rgb(${140 + pulse},90,20)`; ctx.beginPath(); ctx.arc(cx, cy, r + 3, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = `rgb(${160 + pulse},110,30)`; ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = '#ffdc50'; ctx.lineWidth = 3; ctx.stroke();
      pixelText(ctx, 'האכל!', cx, cy - 8, 15, '#fff0b4', { align: 'center' });
    } else {
      ctx.fillStyle = '#503c1e'; ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = '#a08246'; ctx.lineWidth = 3; ctx.stroke();
      pixelText(ctx, 'קפוץ', cx, cy - 8, 15, '#fff', { align: 'center' });
    }
  }

  // ── Menu / diffselect / intro ───────────────────────────────────────────
  _renderMenu() {
    const ctx = this.ctx;
    if (!this._menuMusicPlaying && !this.musicMuted) { this._stopLevelMusic(); menuMusic.play(); this._menuMusicPlaying = true; }
    if (this.uiImgs.home_bg) ctx.drawImage(this.uiImgs.home_bg, 0, 0, SCREEN_W, SCREEN_H);
    else { ctx.fillStyle = '#ffc864'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H); }

    if (this.uiImgs.logo) {
      const floatY = Math.round(8 * Math.sin(this.tick * 0.04));
      const lw = 391, lh = this.uiImgs.logo.height * lw / this.uiImgs.logo.width;
      ctx.drawImage(this.uiImgs.logo, (SCREEN_W - lw) / 2, 40 + floatY, lw, lh);
    } else {
      pixelText(ctx, 'שומר גן החיות', SCREEN_W / 2, 80, 30, '#fff', { align: 'center' });
    }

    const [startR, hsR] = this._menuButtonRects();
    const t = this.tick - this.menuEnterTick;
    const flyOff = delay => { const pr = (t - delay) / 30; if (pr <= 0) return null; const p2 = Math.min(1, pr); const ease = 1 - (1 - p2) ** 3; return Math.round((SCREEN_H - startR.y + 60) * (1 - ease)); };
    const off1 = flyOff(120);
    if (off1 !== null) this._drawSignButton(this.uiImgs.start_sign, startR, off1, 'התחלה', '#28782d', '#82e682', '#dcffdc');
    const off2 = flyOff(130);
    if (off2 !== null) this._drawSignButton(this.uiImgs.scores_sign, hsR, off2, 'שיאים', '#22223c', '#9696d7', '#cdd7ff');
  }

  /** Draws a menu button either as a wooden sign image (if loaded) or a
   * plain rounded-rect fallback with the given label/colors — with a drop
   * shadow, and a highlight when the mouse is hovering over its hit box. */
  _drawSignButton(signImg, r, yOff, label, fill, stroke, textCol, disabled = false) {
    const ctx = this.ctx;
    const cx = r.x + r.w / 2, cy = r.y + yOff + r.h / 2;
    const hovered = !disabled && this.hoverPos && rectHit(this.hoverPos[0], this.hoverPos[1], { x: r.x, y: r.y + yOff, w: r.w, h: r.h });
    const hoverScale = hovered ? 1.06 : 1.0;
    const tilt = 0; // no tilt on hover — highlight only (scale + glow)

    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(tilt);

    // Big, heavy drop shadow behind the sign at all times, stronger still on hover.
    ctx.shadowColor = hovered ? 'rgba(0,0,0,0.75)' : 'rgba(0,0,0,0.65)';
    ctx.shadowBlur = hovered ? 34 : 26;
    ctx.shadowOffsetX = 6;
    ctx.shadowOffsetY = hovered ? 20 : 16;
    if (hovered) {
      // second warm glow pass so the hover state pops in addition to the dark shadow
      ctx.save();
      ctx.shadowColor = 'rgba(255,220,120,0.7)';
      ctx.shadowBlur = 30;
      ctx.shadowOffsetX = 0; ctx.shadowOffsetY = 0;
      if (signImg) {
        const w = r.w * hoverScale, h = signImg.height * w / signImg.width;
        ctx.drawImage(signImg, -w / 2, -h / 2, w, h);
      }
      ctx.restore();
    }

    if (signImg) {
      const w = r.w * hoverScale, h = signImg.height * w / signImg.width;
      if (hovered) ctx.filter = 'brightness(1.12)';
      ctx.drawImage(signImg, -w / 2, -h / 2, w, h);
    } else {
      const w = r.w * hoverScale, h = r.h * hoverScale;
      ctx.fillStyle = fill; ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 14); ctx.fill();
      ctx.strokeStyle = stroke; ctx.lineWidth = 3; ctx.stroke();
      ctx.shadowColor = 'transparent';
      pixelText(ctx, label, 0, -14, 26, textCol, { align: 'center' });
    }
    ctx.restore();
  }
  _menuButtonRects() {
    // Sized for the wooden sign button art (~2.1:1 aspect) rather than the
    // old flat text pills, so both buttons fit on screen without overlapping.
    const bw = 280, bh = 133, gap = 20, bx = (SCREEN_W - bw) / 2, y0 = 560;
    const startR = { x: bx, y: y0, w: bw, h: bh };
    // Scores button: 70% size, 10px higher than its default stacked position.
    const hsScale = 0.7;
    const hsW = bw * hsScale, hsH = bh * hsScale;
    const hsY = y0 + bh + gap - 10;
    const hsR = { x: (SCREEN_W - hsW) / 2, y: hsY, w: hsW, h: hsH };
    return [startR, hsR];
  }
  _handleMenuClick(x, y) {
    if (this.tick - this.menuEnterTick < 120) return;
    const [startR, hsR] = this._menuButtonRects();
    if (rectHit(x, y, startR)) this.state = S.DIFFSELECT;
    else if (rectHit(x, y, hsR)) { this.hsTab = 0; this.hsScope = 'today'; this.state = S.HIGHSCORES; }
  }

  /** Fixed bottom placement shared by every screen's back button, so it sits
   * in the same spot regardless of how much content is above it. */
  _backButtonRect() {
    const backW = 220, backH = this.uiImgs.back_sign ? this.uiImgs.back_sign.height * backW / this.uiImgs.back_sign.width : 48;
    return { x: (SCREEN_W - backW) / 2, y: SCREEN_H - backH - 20, w: backW, h: backH };
  }
  _diffButtonRects() {
    const bw = 330, bh = 74, gap = 20, bx = (SCREEN_W - bw) / 2, y0 = 200;
    const rects = DIFFICULTIES.map((d, i) => [{ x: bx, y: y0 + i * (bh + gap), w: bw, h: bh }, d]);
    return [rects, this._backButtonRect()];
  }
  _handleDiffselectClick(x, y) {
    const [rects, back] = this._diffButtonRects();
    for (const [r, d] of rects) if (rectHit(x, y, r)) { this._startGame(d.key); return; }
    if (rectHit(x, y, back)) this._toMenu();
  }
  _renderDiffselect() {
    const ctx = this.ctx;
    if (this.uiImgs.home_bg) ctx.drawImage(this.uiImgs.home_bg, 0, 0, SCREEN_W, SCREEN_H);
    else { ctx.fillStyle = '#ffc864'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H); }
    ctx.fillStyle = 'rgba(0,0,0,0.66)'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H);
    pixelText(ctx, 'בחרו רמת קושי', SCREEN_W / 2, 120, 26, '#ffebb4', { align: 'center' });
    const [rects, back] = this._diffButtonRects();
    for (const [r, d] of rects) {
      const board = boardAlltime(d.key);
      const top = board.length ? board[0].score : null;
      ctx.fillStyle = d.color + '33'; ctx.strokeStyle = d.color; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.roundRect(r.x, r.y, r.w, r.h, 14); ctx.fill(); ctx.stroke();
      pixelText(ctx, d.name, r.x + r.w / 2, r.y + 12, 24, d.color, { align: 'center' });
      const btxt = top !== null ? `שיא: ${top.toLocaleString()}` : 'שיא: --';
      pixelText(ctx, btxt, r.x + r.w / 2, r.y + 46, 14, '#dcdcd2', { align: 'center' });
    }
    this._drawSignButton(this.uiImgs.back_sign, back, 0, 'חזרה', '#323250', '#a0a0d2', '#d2d2f5');
  }

  _renderIntro() {
    const ctx = this.ctx;
    const d = this.difficulty;
    const coverKey = { easy: 'cover1', medium: 'cover2', hard: 'cover3', impossible: 'cover4' }[d.key];
    const cover = this.uiImgs[coverKey];
    if (cover) {
      const scale = Math.max(SCREEN_W / cover.width, SCREEN_H / cover.height);
      const w = cover.width * scale, h = cover.height * scale;
      ctx.drawImage(cover, (SCREEN_W - w) / 2, (SCREEN_H - h) / 2, w, h);
    } else { ctx.fillStyle = d.color; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H); }
    ctx.fillStyle = 'rgba(0,0,0,0.45)'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H);
    // Level name is the headline — big, bold, outlined so it pops over the cover art.
    pixelText(ctx, d.subtitle, SCREEN_W / 2, SCREEN_H / 2 - 68, 46, '#fff', { align: 'center', stroke: '#000', strokeWidth: 8 });
    pixelText(ctx, d.name, SCREEN_W / 2, SCREEN_H / 2 - 18, 18, d.color, { align: 'center' });
    pixelText(ctx, 'התכוננו!', SCREEN_W / 2, SCREEN_H / 2 + 30, 26, '#ffdc50', { align: 'center' });
    const progress = 1 - this.introTimer / 180;
    ctx.fillStyle = '#282828'; ctx.beginPath(); ctx.roundRect(SCREEN_W / 2 - 100, SCREEN_H / 2 + 80, 200, 12, 6); ctx.fill();
    ctx.fillStyle = d.color; ctx.beginPath(); ctx.roundRect(SCREEN_W / 2 - 100, SCREEN_H / 2 + 80, 200 * progress, 12, 6); ctx.fill();
  }

  // ── Results ──────────────────────────────────────────────────────────────
  _goToResults() {
    this.resultName = '';
    this.resultSubmitted = false;
    this.resultRank = null;
    this.resScope = 'today';
    this.resultEmoji = Math.floor(Math.random() * 10);
    this._emojiFadeFrom = null; this._emojiFadeStart = null; this._emojiAutoTick = this.tick; this._emojiAutoStopped = false;
    this.resultQualifiesDaily = qualifiesForBoard(boardToday(this.resultDiff), this.resultScore);
    this.resultQualifiesAlltime = qualifiesForBoard(boardAlltime(this.resultDiff), this.resultScore);
    this.state = S.RESULTS;
  }
  // Change the ring avatar, kicking off a short crossfade from the old face and
  // resetting the 7-second auto-advance timer (used by both tap and auto-cycle).
  _cycleEmoji(next) {
    this._emojiFadeFrom = this.resultEmoji;
    this._emojiFadeStart = this.tick;
    this.resultEmoji = next;
    this._emojiAutoTick = this.tick;
  }
  async _submitResult() {
    const name = this.resultName.trim();
    if (!name) return;
    await saveScore(this.resultDiff, name, this.resultEmoji, this.resultScore);
    this.resultSubmitted = true;
    const rankIn = list => list.findIndex(e => e.name === name && e.score === this.resultScore && e.emoji === this.resultEmoji);
    this.resultRank = rankIn(boardAlltime(this.resultDiff));
    this.resultTodayRank = rankIn(boardToday(this.resultDiff));
  }
  _resSignRects() {
    const SIGN_W = 430, SIGN_H = Math.round(481 * 430 / 1406), SIGN_X = (SCREEN_W - SIGN_W) / 2, SIGN_Y = 84;
    const ENTRY_SIGN_Y = 150;
    // SAVE/CANCEL use the wooden sign art, both scaled to the same height
    // (their aspect ratios differ a lot post-autocrop — save ~3.6:1, cancel
    // ~2.6:1 — so widths differ instead). The shared height is solved for so
    // the pair's combined width always fits on screen instead of a fixed
    // height (80px) that, at these aspect ratios, overflowed past SCREEN_W.
    const gap = 16, maxTotalW = 400;
    const saveAsp = this.uiImgs.save_sign ? this.uiImgs.save_sign.width / this.uiImgs.save_sign.height : 3.5;
    const cancelAsp = this.uiImgs.cancel_sign ? this.uiImgs.cancel_sign.width / this.uiImgs.cancel_sign.height : 3.5;
    const bh = Math.min(80, (maxTotalW - gap) / (saveAsp + cancelAsp));
    const saveW = bh * saveAsp, cancelW = bh * cancelAsp;
    const bottomY = SCREEN_H - 22, y = bottomY - bh, startX = (SCREEN_W - (saveW + cancelW + gap)) / 2;
    // Play-again / main-menu use the same bottom-anchored, screen-relative sizing
    // as Save/Cancel, from their own art aspect ratios (play on the left = שמור's
    // spot, menu on the right = ביטול's spot).
    const playAsp = this.uiImgs.playagain_sign ? this.uiImgs.playagain_sign.width / this.uiImgs.playagain_sign.height : 1.9;
    const menuAsp = this.uiImgs.mainmenu_sign ? this.uiImgs.mainmenu_sign.width / this.uiImgs.mainmenu_sign.height : 2.6;
    const pmBh = Math.min(80, (maxTotalW - gap) / (playAsp + menuAsp));
    const playW = pmBh * playAsp, menuW = pmBh * menuAsp;
    const pmY = bottomY - pmBh, pmStartX = (SCREEN_W - (playW + menuW + gap)) / 2;
    return {
      SIGN_W, SIGN_H, SIGN_X, SIGN_Y, ENTRY_SIGN_Y,
      SAVE: { x: startX, y, w: saveW, h: bh },
      CANCEL: { x: startX + saveW + gap, y, w: cancelW, h: bh },
      PLAY: { x: pmStartX, y: pmY, w: playW, h: pmBh }, MENU: { x: pmStartX + playW + gap, y: pmY, w: menuW, h: pmBh },
      // Measured on the new nickname.png art (1406×481 content box): circle
      // center ≈ (1167,241), radius ≈ 220, scaled down to the SIGN_W display width.
      CIRC_X: Math.round(1167 * SIGN_W / 1406), CIRC_Y: Math.round(241 * SIGN_W / 1406), CIRC_R: Math.round(220 * SIGN_W / 1406),
    };
  }
  _resPillRects() {
    // Today / all-time toggle bar, sitting just above the leaderboard label.
    // Returns [todayHalf, allHalf, bar]: the halves are click targets, `bar` is
    // the full-image draw rect.
    const S_ = this._resSignRects();
    const labelY = S_.ENTRY_SIGN_Y + S_.SIGN_H + 60 - 22;
    const bw = 300, bh = Math.round(bw / 6.06), gap = 10;
    const bx = (SCREEN_W - bw) / 2, by = labelY - bh - gap;
    const bar = { x: bx, y: by, w: bw, h: bh };
    return [{ x: bx, y: by, w: bw / 2, h: bh }, { x: bx + bw / 2, y: by, w: bw / 2, h: bh }, bar];
  }
  // Today/all-time toggle drawn as a single wooden bar image for `scope`
  // ('today' highlights the right side, 'alltime' the left — matching the art).
  _drawScopeToggle(bar, scope) {
    const img = scope === 'today' ? this.uiImgs.tabs_today : this.uiImgs.tabs_alltime;
    if (img) { this.ctx.drawImage(img, bar.x, bar.y, bar.w, bar.h); return; }
    const ctx = this.ctx, half = bar.w / 2;
    for (const [i, key, label] of [[0, 'today', 'היום'], [1, 'alltime', 'כל הזמנים']]) {
      const on = scope === key, px = bar.x + i * half;
      ctx.fillStyle = on ? '#ebc846' : '#2c2a3a'; ctx.strokeStyle = on ? '#ffeb82' : '#6e6e82'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.roundRect(px + 2, bar.y, half - 4, bar.h, 10); ctx.fill(); ctx.stroke();
      pixelText(ctx, label, px + half / 2, bar.y + bar.h / 2 - 6, 13, on ? '#1e190a' : '#c8c8d7', { align: 'center' });
    }
  }
  _handleResultsKey(e) {
    if (this.resultSubmitted) { if (e.key === ' ' || e.key === 'Enter') this.state = S.DIFFSELECT; return; }
    if (!this.resultQualifiesDaily) { if (e.key === ' ' || e.key === 'Enter') this.state = S.DIFFSELECT; return; }
    // Typing itself (including backspace) is handled by the hidden real
    // <input> in index.html — it's the thing focused, and its 'input' event
    // syncs resultName directly. Only Enter-to-submit is handled here.
    if (e.key === 'Enter') this._submitResult();
  }
  _handleResultsClick(x, y) {
    const S_ = this._resSignRects();
    if (this.resultSubmitted) {
      const [todayPill, allPill] = this._resPillRects();
      if (rectHit(x, y, todayPill)) { this.resScope = 'today'; return; }
      if (rectHit(x, y, allPill)) { this.resScope = 'alltime'; return; }
      if (rectHit(x, y, S_.PLAY)) this.state = S.DIFFSELECT;
      else if (rectHit(x, y, S_.MENU)) this._toMenu();
      return;
    }
    if (!this.resultQualifiesDaily) {
      if (rectHit(x, y, S_.PLAY)) this.state = S.DIFFSELECT;
      else if (rectHit(x, y, S_.MENU)) this._toMenu();
      return;
    }
    const ecx = S_.SIGN_X + S_.CIRC_X, ecy = S_.ENTRY_SIGN_Y + S_.CIRC_Y;
    if (circHit(x, y, ecx, ecy, S_.CIRC_R + 10)) { this._cycleEmoji((this.resultEmoji + 1) % 10); this._emojiAutoStopped = true; return; }
    if (rectHit(x, y, S_.SAVE) && this.resultName.trim()) { this._submitResult(); return; }
    if (rectHit(x, y, S_.CANCEL)) this._toMenu();
  }
  _drawBoard(entries, x, y, w, highlightIdx = null, rows = 10) {
    const ctx = this.ctx;
    const ES = 28;   // leaderboard emoji size (a bit bigger than before)
    // Always render all `rows` numbered slots (1..rows). Empty slots keep their
    // rank number and are otherwise left blank.
    for (let i = 0; i < rows; i++) {
      const ry = y + i * 30;
      const e = entries[i];
      if (i === highlightIdx && e) {
        ctx.fillStyle = 'rgba(46,84,40,1)'; ctx.beginPath(); ctx.roundRect(x, ry - 3, w, 28, 6); ctx.fill();
        ctx.strokeStyle = '#78dc78'; ctx.lineWidth = 2; ctx.stroke();
      }
      const col = i === highlightIdx ? '#fff0aa' : '#dedede';
      pixelText(ctx, `.${i + 1}`, x + w - 8, ry, 15, '#ffc850', { align: 'right' });
      if (!e) continue;
      const eidx = e.emoji ?? 0;
      if (this.emojiCells[eidx]) ctx.drawImage(this.emojiCells[eidx], x + w - 70, ry - 6, ES, ES);
      pixelText(ctx, String(e.name).slice(0, 12), x + w - 78, ry, 15, col, { align: 'right' });
      pixelText(ctx, e.score.toLocaleString(), x + 8, ry, 15, col, { align: 'left' });
    }
  }
  _renderResults() {
    const ctx = this.ctx;
    const d = DIFF_BY_KEY[this.resultDiff] || DIFFICULTIES[0];
    ctx.fillStyle = '#282838'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H);
    ctx.fillStyle = 'rgba(0,0,0,0.65)'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H);
    pixelText(ctx, 'נגמר הזמן!', SCREEN_W / 2, 36, 26, '#ffdc32', { align: 'center' });
    pixelText(ctx, `ניקוד: ${this.resultScore.toLocaleString()}`, SCREEN_W / 2, 70, 20, '#fff0a0', { align: 'center' });
    const S_ = this._resSignRects();
    let signY = S_.SIGN_Y;
    // The leaderboard list sits at this same spot across every variant of
    // this screen (whether or not the nickname sign above it is drawn), so
    // it doesn't jump around depending on submit state.
    const LIST_X = 60, LIST_W = SCREEN_W - 120, LIST_Y = S_.ENTRY_SIGN_Y + S_.SIGN_H + 60, LABEL_Y = LIST_Y - 22;

    if (!this.resultSubmitted && !this.resultQualifiesDaily) {
      pixelText(ctx, 'תוצאה נמוכה מדי. נסה שוב?', SCREEN_W / 2, 100, 20, '#ff9696', { align: 'center' });
      pixelText(ctx, `היום - ${d.name}`, SCREEN_W / 2, LABEL_Y, 14, '#ffc850', { align: 'center' });
      this._drawBoard(boardToday(this.resultDiff), LIST_X, LIST_Y, LIST_W);
      this._drawResultButtons(S_.PLAY, S_.MENU, 'שחקו שוב', 'תפריט ראשי');
    } else if (!this.resultSubmitted) {
      // 1) announcement
      pixelText(ctx, 'שיא יומי חדש!', SCREEN_W / 2, 98, 18, '#fff0a0', { align: 'center' });
      // 2) name input plank (now above the list)
      signY = S_.ENTRY_SIGN_Y;
      if (this.nicknameSign) ctx.drawImage(this.nicknameSign, S_.SIGN_X, signY, S_.SIGN_W, S_.SIGN_H);
      else { ctx.fillStyle = '#644619'; ctx.beginPath(); ctx.roundRect(S_.SIGN_X, signY, S_.SIGN_W, S_.SIGN_H, 10); ctx.fill(); }
      {
        // Avatar ring: auto-advances to the next animal every 7s with a
        // crossfade (a tap cycles it too, via _cycleEmoji).
        const ew = Math.round(S_.CIRC_R * 1.53);
        const ecx = S_.SIGN_X + S_.CIRC_X, ecy = signY + S_.CIRC_Y;
        if (this._emojiAutoTick == null) this._emojiAutoTick = this.tick;
        if (!this._emojiAutoStopped && this.tick - this._emojiAutoTick >= 300) this._cycleEmoji((this.resultEmoji + 1) % 10);
        const drawFace = (idx, alpha) => {
          const cell = this.emojiCells[idx];
          if (!cell) return;
          ctx.save(); ctx.globalAlpha = alpha;
          ctx.drawImage(cell, ecx - ew / 2, ecy - ew / 2, ew, ew);
          ctx.restore();
        };
        const t = this._emojiFadeStart != null ? Math.min(1, (this.tick - this._emojiFadeStart) / 22) : 1;
        if (t < 1 && this._emojiFadeFrom != null) drawFace(this._emojiFadeFrom, 1 - t);
        drawFace(this.resultEmoji, t);
      }
      const fieldCx = S_.SIGN_X + 146, fieldY = signY + 84 - 14;
      pixelText(ctx, this.resultName, fieldCx, fieldY, 26, '#37230a', { align: 'center' });
      if (Math.floor(this.tick / 30) % 2 === 0) {
        // Drawn separately from the name so the blink can't change the centered
        // text's own width (which would shift every already-typed letter each
        // blink). New characters are appended at the string's logical end,
        // which renders on the left for RTL text and the right for LTR.
        const w = this.resultName ? textWidth(ctx, this.resultName, 26) : 0;
        const rtl = isHebrewText(this.resultName);
        const cx = rtl ? fieldCx - w / 2 : fieldCx + w / 2;
        pixelText(ctx, '|', cx, fieldY, 26, '#37230a', { align: rtl ? 'right' : 'left' });
      }
      // 3) highscores list (below the input)
      pixelText(ctx, `היום - ${d.name}`, SCREEN_W / 2, LABEL_Y, 14, '#ffc850', { align: 'center' });
      this._drawBoard(boardToday(this.resultDiff), LIST_X, LIST_Y, LIST_W);
      // 4) save / cancel buttons (below the list)
      const can = !!this.resultName.trim();
      ctx.save(); ctx.globalAlpha = can ? 1 : 0.5;
      this._drawSignButton(this.uiImgs.save_sign, S_.SAVE, 0, 'שמור', '#287828', '#78c878', '#c8ffc8', !can);
      ctx.restore();
      this._drawSignButton(this.uiImgs.cancel_sign, S_.CANCEL, 0, 'ביטול', '#463737', '#be9696', '#ebcdcd');
    } else {
      if (this.resultQualifiesAlltime) pixelText(ctx, 'נשמר! שברת שיא כל הזמנים!', SCREEN_W / 2, signY + 4, 18, '#ffd73c', { align: 'center' });
      else pixelText(ctx, 'נשמר!', SCREEN_W / 2, signY + 4, 22, '#78ff78', { align: 'center' });
      const [, , scopeBar] = this._resPillRects();
      this._drawScopeToggle(scopeBar, this.resScope);
      const entries = this.resScope === 'today' ? boardToday(this.resultDiff) : boardAlltime(this.resultDiff);
      const hi = this.resScope === 'today' ? this.resultTodayRank : this.resultRank;
      const title = `${this.resScope === 'today' ? 'היום' : 'כל הזמנים'} - ${d.name}`;
      pixelText(ctx, title, SCREEN_W / 2, LABEL_Y, 14, '#ffc850', { align: 'center' });
      this._drawBoard(entries, LIST_X, LIST_Y, LIST_W, hi);
      this._drawResultButtons(S_.PLAY, S_.MENU, 'שחקו שוב', 'תפריט ראשי');
    }
  }
  _drawBtn(r, fill, stroke, label, col) {
    const ctx = this.ctx;
    ctx.fillStyle = fill; ctx.strokeStyle = stroke; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.roundRect(r.x, r.y, r.w, r.h, 10); ctx.fill(); ctx.stroke();
    pixelText(ctx, label, r.x + r.w / 2, r.y + 15, 16, col, { align: 'center' });
  }
  _drawResultButtons(playR, menuR, playLabel, menuLabel) {
    this._drawSignButton(this.uiImgs.playagain_sign, playR, 0, playLabel, '#28507a', '#82b4e6', '#dcefff');
    this._drawSignButton(this.uiImgs.mainmenu_sign, menuR, 0, menuLabel, '#5a3c1e', '#c8a06e', '#f0dcc0');
  }

  // ── Highscores ───────────────────────────────────────────────────────────
  _hsLayout() {
    // Difficulty bar: a single wooden 4-segment image. Segment x-fraction
    // ranges measured from difftabs.png, ordered right→left = difficulty 0..3
    // (easy, medium, hard, impossible) to match the game's tab order.
    const dbw = 468, dbh = Math.round(dbw / 7.57), dbx = (SCREEN_W - dbw) / 2, dby = 48;
    const diffBar = { x: dbx, y: dby, w: dbw, h: dbh };
    const segFrac = [[0.731, 0.965], [0.503, 0.724], [0.275, 0.497], [0.028, 0.268]];
    const tabs = segFrac.map((f, i) => [{ x: dbx + f[0] * dbw, y: dby, w: (f[1] - f[0]) * dbw, h: dbh }, i]);
    // Today / all-time toggle
    const bw = 300, bh = Math.round(bw / 6.06), by = 116, bx = (SCREEN_W - bw) / 2;
    const scopeBar = { x: bx, y: by, w: bw, h: bh };
    const todayPill = { x: bx, y: by, w: bw / 2, h: bh };
    const allPill = { x: bx + bw / 2, y: by, w: bw / 2, h: bh };
    return [tabs, todayPill, allPill, this._backButtonRect(), scopeBar, diffBar];
  }
  _handleHighscoresClick(x, y) {
    const [tabs, todayPill, allPill, back] = this._hsLayout();
    for (const [r, i] of tabs) if (rectHit(x, y, r)) { this.hsTab = i; return; }
    if (rectHit(x, y, todayPill)) { this.hsScope = 'today'; return; }
    if (rectHit(x, y, allPill)) { this.hsScope = 'alltime'; return; }
    if (rectHit(x, y, back)) this._toMenu();
  }
  _renderHighscores() {
    const ctx = this.ctx;
    if (this.uiImgs.home_bg) ctx.drawImage(this.uiImgs.home_bg, 0, 0, SCREEN_W, SCREEN_H);
    else { ctx.fillStyle = '#282838'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H); }
    // Lighter dim than before — enough to keep the board/text legible without
    // hiding the cover art, so this actually reads as "the same background"
    // as the (fully bright) main menu instead of a nearly-black screen.
    ctx.fillStyle = 'rgba(0,0,0,0.35)'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H);
    pixelText(ctx, 'שיאים', SCREEN_W / 2, 18, 26, '#ffdc3c', { align: 'center' });
    const [tabs, todayPill, allPill, back, scopeBar, diffBar] = this._hsLayout();
    if (this.uiImgs.difftabs) ctx.drawImage(this.uiImgs.difftabs, diffBar.x, diffBar.y, diffBar.w, diffBar.h);
    for (const [r, i] of tabs) {
      const d = DIFFICULTIES[i], sel = i === this.hsTab;
      if (this.uiImgs.difftabs) {
        // highlight the selected segment with a golden glow; dim the others
        ctx.save();
        ctx.beginPath(); ctx.roundRect(r.x + 3, r.y + 7, r.w - 6, r.h - 14, 6);
        if (sel) { ctx.fillStyle = 'rgba(255,210,90,0.32)'; ctx.fill(); ctx.strokeStyle = '#ffe27a'; ctx.lineWidth = 3; ctx.stroke(); }
        else { ctx.fillStyle = 'rgba(0,0,0,0.30)'; ctx.fill(); }
        ctx.restore();
      } else { // fallback: flat coloured tabs
        ctx.fillStyle = sel ? d.color : '#282834'; ctx.fillRect(r.x, r.y, r.w, r.h);
        if (sel) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.strokeRect(r.x, r.y, r.w, r.h); }
      }
      let ts = 20;
      while (ts > 11 && textWidth(ctx, d.name, ts) > r.w - 12) ts -= 1;
      pixelText(ctx, d.name, r.x + r.w / 2, r.y + r.h / 2 - ts / 2 - 1, ts, sel ? '#fff2c0' : '#c8b48a', { align: 'center' });
    }
    this._drawScopeToggle(scopeBar, this.hsScope);
    const cur = DIFFICULTIES[this.hsTab];
    const entries = this.hsScope === 'today' ? boardToday(cur.key) : boardAlltime(cur.key);
    const subtitle = `${cur.name} - ${this.hsScope === 'today' ? 'היום' : 'כל הזמנים'}`;
    pixelText(ctx, subtitle, SCREEN_W / 2, 172, 15, cur.color, { align: 'center' });
    this._drawBoard(entries, 40, 202, SCREEN_W - 80);
    this._drawSignButton(this.uiImgs.back_sign, back, 0, 'חזרה', '#323250', '#a0a0d2', '#d2d2f5');
  }

  // ── Settings ─────────────────────────────────────────────────────────────
  _renderSettingsBtn() {
    const ctx = this.ctx;
    const bx = SCREEN_W - 38, by = SCREEN_H - 50, r = 22;
    if (this.uiImgs.settings_icon) {
      const d = r * 2 * (this.state === S.SETTINGS ? 1.08 : 1.0);
      ctx.drawImage(this.uiImgs.settings_icon, bx - d / 2, by - d / 2, d, d);
    } else {
      ctx.fillStyle = this.state === S.SETTINGS ? '#b48c3c' : '#504632';
      ctx.beginPath(); ctx.arc(bx, by, 20, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = '#c8b464'; ctx.lineWidth = 2; ctx.stroke();
      ctx.font = '16px sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = '#e0c878';
      ctx.fillText('⚙', bx, by);
    }
  }
  // Music button's box: sized off music_on's own aspect ratio so the layout
  // doesn't jitter when toggling between the (slightly differently sized) on/off art.
  _musicBtnRect(py) {
    const bw = 260;
    const ref = this.uiImgs.music_on;
    const bh = ref ? ref.height * bw / ref.width : 50;
    return { x: (SCREEN_W - bw) / 2, y: py + 54, w: bw, h: bh };
  }
  _renderSettings() {
    const ctx = this.ctx;
    ctx.fillStyle = 'rgba(0,0,0,0.66)'; ctx.fillRect(0, 0, SCREEN_W, SCREEN_H);
    const PW = 340, PH = 460, px = (SCREEN_W - PW) / 2, py = (SCREEN_H - PH) / 2;
    ctx.fillStyle = '#1c160e'; ctx.strokeStyle = '#b49638'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.roundRect(px, py, PW, PH, 12); ctx.fill(); ctx.stroke();
    pixelText(ctx, 'הגדרות', SCREEN_W / 2, py + 16, 22, '#ffdc50', { align: 'center' });

    const musicR = this._musicBtnRect(py);
    const musicImg = this.musicMuted ? this.uiImgs.music_off : this.uiImgs.music_on;
    if (musicImg) ctx.drawImage(musicImg, musicR.x, musicR.y, musicR.w, musicR.h);
    else {
      ctx.fillStyle = this.musicMuted ? '#5a2828' : '#286428';
      ctx.beginPath(); ctx.roundRect(musicR.x, musicR.y, musicR.w, musicR.h, 8); ctx.fill();
      ctx.strokeStyle = '#a08c3c'; ctx.lineWidth = 2; ctx.stroke();
      pixelText(ctx, `מוזיקה:  ${this.musicMuted ? 'כבוי' : 'פועל'}`, SCREEN_W / 2, musicR.y + 15, 16, this.musicMuted ? '#f06464' : '#78f078', { align: 'center' });
    }

    const sfxY = musicR.y + musicR.h + 14;
    const sfxBw = 260, sfxBh = 50, sfxBx = (SCREEN_W - sfxBw) / 2;
    ctx.fillStyle = this.sfxMuted ? '#5a2828' : '#286428';
    ctx.beginPath(); ctx.roundRect(sfxBx, sfxY, sfxBw, sfxBh, 8); ctx.fill();
    ctx.strokeStyle = '#a08c3c'; ctx.lineWidth = 2; ctx.stroke();
    pixelText(ctx, `אפקטים:  ${this.sfxMuted ? 'כבוי' : 'פועל'}`, SCREEN_W / 2, sfxY + 15, 16, this.sfxMuted ? '#f06464' : '#78f078', { align: 'center' });

    const restartY = sfxY + sfxBh + 16;
    this._drawBtn({ x: px + PW / 2 - 70, y: restartY, w: 140, h: 44 }, '#641e1e', '#dc5050', 'התחל מחדש', '#ffa0a0');
    const menuY = restartY + 44 + 10;
    this._drawBtn({ x: px + PW / 2 - 70, y: menuY, w: 140, h: 44 }, '#23375f', '#78a0e6', 'ראשי', '#bed7ff');
    this._drawBtn({ x: px + PW / 2 - 60, y: py + PH - 60, w: 120, h: 40 }, '#3c3218', '#b49638', 'סגור', '#c8c8c8');
  }
  _handleSettingsClick(x, y) {
    const PW = 340, PH = 460, px = (SCREEN_W - PW) / 2, py = (SCREEN_H - PH) / 2;
    const musicR = this._musicBtnRect(py);
    if (rectHit(x, y, musicR)) { this._setMusicMute(!this.musicMuted); return; }
    const sfxY = musicR.y + musicR.h + 14, sfxBw = 260, sfxBh = 50, sfxBx = (SCREEN_W - sfxBw) / 2;
    if (x >= sfxBx && x <= sfxBx + sfxBw && y >= sfxY && y <= sfxY + sfxBh) { this.sfxMuted = !this.sfxMuted; return; }
    const restartY = sfxY + sfxBh + 16;
    if (x >= px + PW / 2 - 70 && x <= px + PW / 2 + 70 && y >= restartY && y <= restartY + 44) this._startGame(this.difficulty.key);
    else {
      const menuY = restartY + 44 + 10;
      if (x >= px + PW / 2 - 70 && x <= px + PW / 2 + 70 && y >= menuY && y <= menuY + 44) this._toMenu();
      else if (x >= px + PW / 2 - 60 && x <= px + PW / 2 + 60 && y >= py + PH - 60 && y <= py + PH - 20) this._closeSettings();
    }
  }
}

function overlap(a, b) { return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y; }
