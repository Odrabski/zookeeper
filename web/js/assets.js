// Image loading + autocrop + height-scaled frame caching.
// Mirrors game.py's _make_frame_getter/_autocrop pipeline, simplified: every
// source PNG here already has real alpha transparency (verified against the
// packaged assets), so color-keying isn't needed — just trim to the opaque
// bounding box and scale to the requested display height.

const _imgCache = new Map();
function loadImage(src) {
  if (_imgCache.has(src)) return _imgCache.get(src);
  const p = new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });
  _imgCache.set(src, p);
  return p;
}

function toCanvas(img) {
  const c = document.createElement('canvas');
  c.width = img.width; c.height = img.height;
  c.getContext('2d').drawImage(img, 0, 0);
  return c;
}

function bboxOf(c) {
  let data;
  try {
    data = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  } catch (e) {
    return null; // CORS-tainted canvas (shouldn't happen for same-origin assets)
  }
  let x0 = c.width, x1 = -1, y0 = c.height, y1 = -1;
  for (let y = 0; y < c.height; y++) {
    for (let x = 0; x < c.width; x++) {
      const a = data[(y * c.width + x) * 4 + 3];
      if (a > 10) {
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < y0) y0 = y;
        if (y > y1) y1 = y;
      }
    }
  }
  return x1 < x0 ? null : { x0, y0, x1, y1 };
}

/**
 * Crop a set of same-pose frames to a SHARED bounding box (the union of each
 * frame's opaque content). Cropping each frame independently would trim a
 * different amount off each one, so the sprite would visibly change size
 * frame-to-frame during the walk cycle — union-cropping keeps every frame's
 * content at a fixed offset within the canvas so playback stays a constant size.
 */
function cropToUnion(canvases) {
  const boxes = canvases.map(bboxOf);
  const valid = boxes.filter(Boolean);
  if (!valid.length) return canvases;
  const x0 = Math.min(...valid.map(b => b.x0));
  const y0 = Math.min(...valid.map(b => b.y0));
  const x1 = Math.max(...valid.map(b => b.x1));
  const y1 = Math.max(...valid.map(b => b.y1));
  const w = x1 - x0 + 1, h = y1 - y0 + 1;
  return canvases.map(c => {
    const out = document.createElement('canvas');
    out.width = w; out.height = h;
    out.getContext('2d').drawImage(c, x0, y0, w, h, 0, 0, w, h);
    return out;
  });
}

/**
 * Shift each frame (padding the canvas, never cropping) so its content's
 * horizontal center lines up with the set's average — without this, frames
 * whose art isn't perfectly centered within its own source canvas (common
 * with sheet-sliced sprites) visibly shift left/right every animation tick.
 */
function normalizeHorizontal(canvases) {
  if (canvases.length < 2) return canvases;
  const centers = canvases.map(c => {
    const b = bboxOf(c);
    return b ? (b.x0 + b.x1) / 2 : c.width / 2;
  });
  const avg = centers.reduce((a, b) => a + b, 0) / centers.length;
  const shifts = centers.map(c => Math.round(avg - c));
  const pad = Math.max(...shifts.map(Math.abs));
  if (pad === 0) return canvases;
  return canvases.map((c, i) => {
    const out = document.createElement('canvas');
    out.width = c.width + 2 * pad; out.height = c.height;
    out.getContext('2d').drawImage(c, pad + shifts[i], 0);
    return out;
  });
}

function shiftCanvasX(c, dx) {
  if (!dx) return c;
  const out = document.createElement('canvas');
  out.width = c.width; out.height = c.height;
  out.getContext('2d').drawImage(c, dx, 0);
  return out;
}

function flipCanvas(c) {
  const out = document.createElement('canvas');
  out.width = c.width; out.height = c.height;
  const ctx = out.getContext('2d');
  ctx.translate(c.width, 0); ctx.scale(-1, 1);
  ctx.drawImage(c, 0, 0);
  return out;
}

function sliceSheet(img, cells, flip = false) {
  const cw = Math.floor(img.width / cells);
  const cols = [];
  for (let i = 0; i < cells; i++) cols.push([i * cw, (i + 1) * cw]);
  return sliceSheetCols(img, cols, flip);
}

/**
 * Slices a sprite sheet using explicit [x0, x1) column ranges instead of
 * equal division — needed when the sheet's frames aren't evenly spaced/sized,
 * where naive equal-width slicing cuts each frame at a different point
 * relative to its own content and makes it visibly shift frame-to-frame.
 */
function sliceSheetCols(img, cols, flip = false) {
  const out = [];
  for (const [x0, x1] of cols) {
    const cw = x1 - x0;
    const c = document.createElement('canvas');
    c.width = cw; c.height = img.height;
    const ctx = c.getContext('2d');
    if (flip) {
      ctx.translate(cw, 0); ctx.scale(-1, 1);
    }
    ctx.drawImage(img, x0, 0, cw, img.height, 0, 0, cw, img.height);
    out.push(c);
  }
  return out;
}

/** Builds a sprite object: { getFrames(targetH) -> [{canvas,w,h}], fedIndex } */
export class AnimalSprite {
  constructor(dir, config) {
    this.dir = dir;
    this.config = config;
    this._raw = null;      // Promise<[autocropped canvas, ...]> (walk..., fed last)
    this._scaled = new Map(); // targetH -> [{canvas,w,h}, ...]
  }

  async _loadRaw() {
    if (this._raw) return this._raw;
    this._raw = (async () => {
      const cfg = this.config;
      const base = `assets/animals/${cfg.dir || this.dir}/`;
      let raw = [];
      if (cfg.sheet) {
        const img = await loadImage(base + cfg.sheet);
        raw = cfg.cols ? sliceSheetCols(img, cfg.cols, !!cfg.flip) : sliceSheet(img, cfg.cells, !!cfg.flip);
      } else {
        raw = await Promise.all(cfg.frames.map(f => loadImage(base + f).then(toCanvas)));
        if (cfg.flip) raw = raw.map(flipCanvas);
      }
      // Union-crop the WALK frames together so the sprite doesn't change size
      // frame-to-frame, then re-center any frame not horizontally aligned.
      let walk = normalizeHorizontal(cropToUnion(raw));
      // The horse's 3 frames aren't really a walk cycle — they're a growing
      // thought-bubble (small dots → a full apple). Since the bubble's own
      // size/position varies a lot between frames, normalizeHorizontal (which
      // centers on the WHOLE frame's content, bubble included) ends up
      // measurably sliding the horse's actual body sideways — up to ~48px by
      // the final frame. Hand-measured correction, applied on top.
      const MANUAL_WALK_SHIFT = { horse: [0, -9, -48] };
      const manualShift = MANUAL_WALK_SHIFT[this.dir];
      if (manualShift) walk = walk.map((c, i) => shiftCanvasX(c, manualShift[i] || 0));
      if (!cfg.fed) return walk;
      // The "fed" pose usually comes from its own separate artwork with
      // different padding — cropping it to the walk frames' shared canvas
      // would dilute it against a bigger canvas and make it render too small,
      // so it gets its own independent tight crop instead.
      let fedCanvas = await loadImage(base + cfg.fed).then(toCanvas);
      if (cfg.flip) fedCanvas = flipCanvas(fedCanvas);
      const box = bboxOf(fedCanvas);
      if (box) {
        const w = box.x1 - box.x0 + 1, h = box.y1 - box.y0 + 1;
        const out = document.createElement('canvas');
        out.width = w; out.height = h;
        out.getContext('2d').drawImage(fedCanvas, box.x0, box.y0, w, h, 0, 0, w, h);
        fedCanvas = out;
      }
      return [...walk, fedCanvas];
    })();
    return this._raw;
  }

  async getFrames(targetH) {
    const key = Math.round(targetH);
    if (this._scaled.has(key)) return this._scaled.get(key);
    const raw = await this._loadRaw();
    const frames = raw.map(canvas => {
      const h = Math.max(4, Math.round(key));
      const w = Math.max(1, Math.round(canvas.width * h / canvas.height));
      return { canvas, w, h };
    });
    this._scaled.set(key, frames);
    return frames;
  }
}

const _spriteCache = new Map();
export function getAnimalSprite(name, config) {
  if (!_spriteCache.has(name)) _spriteCache.set(name, new AnimalSprite(name, config));
  return _spriteCache.get(name);
}

// Generic (non-animal) image loader with simple in-memory cache, for UI/platform art.
export async function img(path) {
  return loadImage(path);
}

/** Trims an image's large transparent margins down to its opaque content. */
export function autocropImg(image) {
  const box = bboxOf(toCanvas(image));
  if (!box) return image;
  const w = box.x1 - box.x0 + 1, h = box.y1 - box.y0 + 1;
  const out = document.createElement('canvas');
  out.width = w; out.height = h;
  out.getContext('2d').drawImage(image, box.x0, box.y0, w, h, 0, 0, w, h);
  return out;
}

export { loadImage };
