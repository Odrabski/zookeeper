import { FEED_FRAMES, DEATH_FRAMES, INVINC_FRAMES, GRAVITY, JUMP_VEL, PLAYER_SPEED } from './constants.js';

function rectsOverlap(a, b) {
  return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}
export { rectsOverlap };

export class FeedingStation {
  static PENDING = 'pending'; static ACTIVE = 'active'; static FED = 'fed'; static MISSED = 'missed';
  constructor(x, y, animalId) {
    this.x = x; this.y = y; this.animalId = animalId;
    this.state = FeedingStation.PENDING;
    this.progress = 0;
    this.particles = [];
    this.bowlKey = Math.floor(Math.random() * 5);
  }
  isNear(px, py, onGround) {
    return Math.abs(px - this.x) < 52 && onGround && this.state === FeedingStation.PENDING;
  }
  bowlRect() { return { x: this.x - 66, y: this.y - 30, w: 40, h: 15 }; }
  tickFeed(speed = 1) {
    if (this.state !== FeedingStation.ACTIVE) return false;
    this.progress = Math.min(1, this.progress + speed / FEED_FRAMES);
    if (this.progress >= 1) { this.state = FeedingStation.FED; this._burst(); return true; }
    return false;
  }
  _burst() {
    const cols = ['#ffdc32', '#64dc64', '#ff6464', '#64c8ff'];
    for (let i = 0; i < 28; i++) {
      const ang = Math.random() * Math.PI * 2;
      const spd = 1.5 + Math.random() * 3;
      this.particles.push({
        x: this.x, y: this.y - 20, vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd,
        life: 30 + Math.random() * 25, col: cols[Math.floor(Math.random() * cols.length)],
      });
    }
  }
  updateParticles() {
    this.particles = this.particles.filter(p => {
      p.x += p.vx; p.y += p.vy; p.vy += 0.15; p.life -= 1;
      return p.life > 0;
    });
  }
}

export class Coin {
  static RADIUS = 28;
  constructor(x, y) { this.x = x; this.y = y; this.collected = false; this.shining = false; this.shineEndTick = 0; }
  rect() { const r = Coin.RADIUS; return { x: this.x - r, y: this.y - r, w: r * 2, h: r * 2 }; }
}

export class Player {
  static RUNNING = 'run'; static JUMPING = 'jump'; static FEEDING = 'feed'; static DEAD = 'dead';
  constructor(x, y) {
    this.x = x; this.y = y; this.velY = 0;
    this.state = Player.RUNNING;
    this.onGround = false;
    this.animFrame = 0; this.animTimer = 0;
    this.feedTimer = 0; this.deathTimer = 0; this.invinc = 0;
    this.currentFeeder = null;
    this.needsRespawn = false;
    this.speedBoostTimer = 0;
    this.hazardSlow = 1.0;
    this.hopFromHazard = false;
    this.superJumped = false;
    this.w = 28; this.h = 42;
    this.jumpLaunchTimer = 0; this.landTimer = 0; this.duckTimer = 0;
    this.levelSpeed = PLAYER_SPEED;
  }
  rect() { return { x: this.x - this.w / 2, y: this.y - this.h, w: this.w, h: this.h }; }
  velX(baseSpeed = PLAYER_SPEED) {
    const spd = baseSpeed * (this.speedBoostTimer > 0 ? 2.0 : 1.0) * this.hazardSlow;
    return (this.state === Player.RUNNING || this.state === Player.JUMPING) ? spd : 0;
  }
  jump() {
    if (this.onGround && this.state !== Player.FEEDING && this.state !== Player.DEAD) {
      if (this.hazardSlow < 1.0) {
        this.velY = JUMP_VEL * Math.sqrt(0.05);
        this.hopFromHazard = true;
      } else {
        this.velY = JUMP_VEL;
        this.hopFromHazard = false;
      }
      this.state = Player.JUMPING;
      this.onGround = false;
      this.jumpLaunchTimer = 8;
      this.landTimer = 0;
    }
  }
  startFeed(feeder) { this.state = Player.FEEDING; this.feedTimer = FEED_FRAMES; this.currentFeeder = feeder; feeder.state = FeedingStation.ACTIVE; }
  finishFeed() { this.state = Player.RUNNING; this.feedTimer = 0; this.currentFeeder = null; }
  die() {
    if (this.invinc > 0) return;
    this.state = Player.DEAD; this.velY = -9; this.deathTimer = DEATH_FRAMES;
  }
  respawn(x, y) {
    this.x = x; this.y = y; this.velY = 0; this.onGround = false;
    this.state = Player.RUNNING; this.invinc = INVINC_FRAMES; this.needsRespawn = false;
  }
  update(platforms, groundY) {
    if (this.state === Player.DEAD) {
      this.deathTimer -= 1; this.y += this.velY; this.velY += 0.3;
      if (this.deathTimer <= 0) this.needsRespawn = true;
      return;
    }
    if (this.invinc > 0) this.invinc -= 1;
    if (this.state === Player.FEEDING) { this.feedTimer -= 1; this.animTimer = 0; return; }

    this.velY = Math.min(this.velY + GRAVITY, 20);
    this.y += this.velY;
    this.onGround = false;
    const pr = this.rect();
    for (const plat of platforms) {
      if (rectsOverlap(pr, plat)) {
        if (this.velY >= 0 && pr.y + pr.h - this.velY - 4 <= plat.y) {
          this.y = plat.y + 3; this.velY = 0; this.onGround = true;
          if (this.state === Player.JUMPING) { this.state = Player.RUNNING; this.landTimer = 14; }
        }
      }
    }
    if (this.y >= groundY) {
      this.y = groundY; this.velY = 0; this.onGround = true;
      if (this.state === Player.JUMPING) { this.state = Player.RUNNING; this.landTimer = 14; }
    }
    if (this.landTimer === 0) this.x += this.velX(this.levelSpeed);
    if (this.jumpLaunchTimer > 0) this.jumpLaunchTimer -= 1;
    if (this.landTimer > 0) this.landTimer -= 1;
    if (this.duckTimer > 0) this.duckTimer -= 1;

    this.animTimer += 1;
    if (this.onGround && this.animTimer >= 8) { this.animTimer = 0; this.animFrame = (this.animFrame + 1) % 4; }
  }
}
