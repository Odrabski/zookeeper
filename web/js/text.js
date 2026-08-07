// Text rendering — canvas has native bidi + RTL support, so unlike the
// pygame version we don't need to manually reverse Hebrew strings.
const HEB_RE = /[֐-׿]/;

let fontReady = false;
export async function loadFonts() {
  if (fontReady) return;
  const face = new FontFace('MiriamMono', 'url(assets/fonts/MiriamMonoCLM-Bold.ttf)');
  await face.load();
  document.fonts.add(face);
  fontReady = true;
}

export function pixelText(ctx, text, x, y, size, color, { align = 'left', baseline = 'top', stroke = null, strokeWidth = 6 } = {}) {
  const isHeb = HEB_RE.test(text);
  ctx.save();
  ctx.direction = isHeb ? 'rtl' : 'ltr';
  ctx.font = `bold ${size}px ${isHeb ? 'MiriamMono, sans-serif' : "'Courier New', monospace"}`;
  ctx.textAlign = align;
  ctx.textBaseline = baseline;
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = strokeWidth;
    ctx.lineJoin = 'round';
    ctx.strokeText(text, x, y);
  }
  ctx.fillStyle = color;
  ctx.fillText(text, x, y);
  ctx.restore();
}

export function isHebrewText(text) {
  return HEB_RE.test(text);
}

export function textWidth(ctx, text, size) {
  const isHeb = HEB_RE.test(text);
  ctx.save();
  ctx.font = `bold ${size}px ${isHeb ? 'MiriamMono, sans-serif' : "'Courier New', monospace"}`;
  const w = ctx.measureText(text).width;
  ctx.restore();
  return w;
}
