// Synthesized audio — ports game.py's numpy tone/arp/chiptune generators to
// the Web Audio API. SFX are scheduled live; music tracks are pre-rendered
// once via OfflineAudioContext (mirrors _synth() building one full buffer)
// then looped via AudioBufferSourceNode.

let _ctx = null;
function ctx() {
  if (!_ctx) _ctx = new (window.AudioContext || window.webkitAudioContext)();
  return _ctx;
}
export function resumeAudio() {
  if (_ctx && _ctx.state === 'suspended') _ctx.resume();
}

const SHAPE_MAP = { sine: 'sine', square: 'square', saw: 'sawtooth', noise: 'square' };

function playTone(freq, ms, { vol = 0.28, shape = 'sine' } = {}) {
  const ac = ctx();
  const osc = ac.createOscillator();
  const gain = ac.createGain();
  osc.type = SHAPE_MAP[shape] || 'sine';
  osc.frequency.value = freq;
  const now = ac.currentTime;
  const dur = ms / 1000;
  const fadeStart = now + dur * 0.75;
  gain.gain.setValueAtTime(vol, now);
  gain.gain.setValueAtTime(vol, fadeStart);
  gain.gain.linearRampToValueAtTime(0.0001, now + dur);
  osc.connect(gain).connect(ac.destination);
  osc.start(now);
  osc.stop(now + dur + 0.02);
}

function playArp(freqs, msEach, { vol = 0.28, shape = 'sine' } = {}) {
  const ac = ctx();
  let t = ac.currentTime;
  const dur = msEach / 1000;
  for (const freq of freqs) {
    const osc = ac.createOscillator();
    const gain = ac.createGain();
    osc.type = SHAPE_MAP[shape] || 'sine';
    osc.frequency.value = freq;
    const fadeStart = t + dur * 0.55;
    gain.gain.setValueAtTime(vol, t);
    gain.gain.setValueAtTime(vol, fadeStart);
    gain.gain.linearRampToValueAtTime(0.0001, t + dur);
    osc.connect(gain).connect(ac.destination);
    osc.start(t);
    osc.stop(t + dur + 0.02);
    t += dur;
  }
}

// Looping alarm sound (river/quicksand/lava wade warning) — needs start/stop handles.
class LoopingArp {
  constructor(freqs, msEach, opts) { this.freqs = freqs; this.msEach = msEach; this.opts = opts; this._timer = null; this._playing = false; }
  start() {
    if (this._playing) return;
    this._playing = true;
    const cycleMs = this.msEach * this.freqs.length;
    const tick = () => { if (this._playing) { playArp(this.freqs, this.msEach, this.opts); this._timer = setTimeout(tick, cycleMs); } };
    tick();
  }
  stop() { this._playing = false; if (this._timer) clearTimeout(this._timer); this._timer = null; }
}

export const SFX = {
  jump: () => playTone(440, 80, { shape: 'square' }),
  land: () => playTone(120, 50, { shape: 'square' }),
  coin: () => playArp([1047, 1319, 1760], 55, { vol: 0.26 }),
  eat: () => playArp([784, 523], 70, { vol: 0.32, shape: 'square' }),
  die: () => playTone(150, 420, { shape: 'saw' }),
  click: () => playTone(660, 40, { shape: 'square' }),
  roar: () => playTone(80, 280, { shape: 'saw' }),
  trumpet: () => playTone(440, 200, { shape: 'saw' }),
  bleat: () => playTone(320, 160, { shape: 'saw' }),
  neigh: () => playTone(300, 200, { shape: 'saw' }),
  squawk: () => playTone(900, 100, { shape: 'square' }),
  growl: () => playTone(60, 250, { shape: 'saw' }),
  crow: () => playTone(600, 150, { shape: 'square' }),
  chirp: () => playTone(1200, 80, { shape: 'sine' }),
  squeak: () => playTone(800, 80, { shape: 'sine' }),
  screech: () => playTone(700, 200, { shape: 'saw' }),
  wail: () => playTone(500, 200, { shape: 'sine' }),
  grunt: () => playTone(100, 200, { shape: 'square' }),
  snuffle: () => playTone(400, 100, { shape: 'sine' }),
};

export const dangerLoop = new LoopingArp([620, 466], 240, { vol: 0.16, shape: 'square' });

// ── Music: pre-render a note sequence into an AudioBuffer via OfflineAudioContext ──
async function renderMusic(notes, bpm) {
  const bps = bpm / 60;
  const sr = 22050;
  let totalSec = 0;
  for (const [, , beats] of notes) totalSec += beats / bps;
  const offline = new OfflineAudioContext(2, Math.ceil(sr * totalSec), sr);
  let t = 0;
  for (const [lead, bass, beats] of notes) {
    const dur = beats / bps;
    if (lead > 0) {
      const osc = offline.createOscillator();
      const gain = offline.createGain();
      osc.type = 'square'; osc.frequency.value = lead;
      gain.gain.setValueAtTime(0.17, t);
      gain.gain.exponentialRampToValueAtTime(0.17 * 0.28, t + Math.min(dur, 2.5));
      osc.connect(gain).connect(offline.destination);
      osc.start(t); osc.stop(t + dur);
    }
    if (bass > 0) {
      const osc = offline.createOscillator();
      const gain = offline.createGain();
      osc.type = 'triangle'; osc.frequency.value = bass;
      gain.gain.setValueAtTime(0.09, t);
      gain.gain.exponentialRampToValueAtTime(0.09 * 0.08, t + Math.min(dur, 1.0));
      osc.connect(gain).connect(offline.destination);
      osc.start(t); osc.stop(t + dur);
    }
    t += dur;
  }
  return offline.startRendering();
}

class MusicTrack {
  constructor(builder) { this._builder = builder; this._buffer = null; this._src = null; }
  async _ensure() { if (!this._buffer) this._buffer = await this._builder(); return this._buffer; }
  async play() {
    const buf = await this._ensure();
    this.stop();
    const ac = ctx();
    const src = ac.createBufferSource();
    src.buffer = buf; src.loop = true;
    src.connect(ac.destination);
    src.start();
    this._src = src;
  }
  stop() { if (this._src) { try { this._src.stop(); } catch (e) {} this._src = null; } }
}

function buildMenuNotes() {
  const C3 = 131, G3 = 196;
  const C5 = 523, D5 = 587, E5 = 659, G5 = 784, A5 = 880, C6 = 1047;
  const A = [[C5, C3, .5], [E5, G3, .5], [G5, C3, .5], [A5, G3, .5], [C6, C3, 1], [A5, G3, .5], [G5, C3, .5]];
  const B = [[G5, C3, .5], [E5, G3, .5], [C5, C3, .5], [D5, G3, .5], [E5, C3, 1], [C5, G3, 1]];
  let seq = [...A, ...A, ...A, ...A, ...A, ...A, ...A, ...A, ...B, ...B, ...B, ...B, ...A, ...A, ...A, ...A];
  seq = [...seq, ...seq];
  return seq;
}

function buildLevelNotes(idx) {
  if (idx === 0) {
    const F3 = 175, C4 = 261, F4 = 349, F5 = 698, G5 = 784, A5 = 880, C6 = 1047;
    const A = [[F5, F3, .5], [A5, C4, .5], [C6, F3, .5], [A5, C4, .5], [F5, F3, 1], [G5, C4, .5], [A5, F3, .5]];
    const B = [[C6, F3, .5], [A5, C4, .5], [G5, F3, .5], [F5, C4, .5], [A5, F3, 1], [F5, C4, 1]];
    return [...A, ...A, ...A, ...A, ...B, ...B, ...A, ...A, ...A, ...A, ...B, ...B, ...A, ...A];
  } else if (idx === 1) {
    const E3 = 165, B3 = 247, A3 = 220;
    const E5 = 659, G5 = 784, A5 = 880, B5 = 988, D6 = 1175;
    const A = [[E5, E3, .5], [G5, B3, .5], [B5, E3, .5], [A5, B3, .5], [G5, E3, 1], [E5, B3, .5], [G5, A3, .5]];
    const B = [[B5, E3, .5], [A5, B3, .5], [G5, E3, .5], [E5, A3, .5], [A5, E3, 1], [G5, B3, 1]];
    const Cn = [[D6, E3, .5], [B5, B3, .5], [A5, A3, .5], [G5, E3, .5], [E5, E3, 1.5], [0, 0, .5]];
    return [...A, ...A, ...A, ...A, ...B, ...B, ...Cn, ...Cn, ...A, ...A, ...A, ...A, ...B, ...B, ...Cn, ...Cn, ...A, ...A];
  } else {
    const A2 = 110, E3 = 165, A3 = 220;
    const A5 = 880, C6 = 1047, D6 = 1175, E6 = 1319, G6 = 1568;
    const A = [[A5, A2, .5], [C6, E3, .5], [E6, A2, .5], [D6, E3, .5], [C6, A2, 1], [A5, A3, .5], [C6, E3, .5]];
    const B = [[E6, A2, .5], [D6, E3, .5], [C6, A2, .5], [A5, A3, .5], [D6, A2, 1], [C6, E3, 1]];
    const Cn = [[G6, A2, .5], [E6, E3, .5], [D6, A2, .5], [C6, A3, .5], [A5, A2, 1.5], [0, 0, .5]];
    return [...A, ...A, ...A, ...A, ...B, ...B, ...Cn, ...Cn, ...A, ...A, ...A, ...A, ...B, ...B, ...Cn, ...Cn, ...A, ...A, ...A, ...A];
  }
}

export const menuMusic = new MusicTrack(() => renderMusic(buildMenuNotes(), 120));
export const levelMusic = [
  new MusicTrack(() => renderMusic(buildLevelNotes(0), 100)),
  new MusicTrack(() => renderMusic(buildLevelNotes(1), 115)),
  new MusicTrack(() => renderMusic(buildLevelNotes(2), 138)),
];
