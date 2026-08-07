// Leaderboard: same online API the pygbag build used (jungle-scores.vercel.app),
// with a local cache so boards render instantly and refresh in the background.
// Mirrors game.py's _board_alltime / _board_today / _save_score / _qualifies_for_board.

const API = 'https://jungle-scores.vercel.app/api/scores';
const GMT2_OFFSET_MS = 2 * 60 * 60 * 1000;

export function todayStr() {
  const d = new Date(Date.now() + GMT2_OFFSET_MS);
  return d.toISOString().slice(0, 10);
}

const _cache = {}; // `${difficulty}:${scope}:${date}` -> entries[]
const _lastFetch = {};
const COOLDOWN_MS = 4000;

function cacheKey(difficulty, scope, date) { return `${difficulty}:${scope}:${date || ''}`; }

async function fetchBoard(difficulty, scope, date) {
  try {
    const params = new URLSearchParams({ difficulty, scope });
    if (scope === 'today') params.set('date', date);
    const res = await fetch(`${API}?${params}`);
    if (!res.ok) return;
    const entries = await res.json();
    if (Array.isArray(entries)) _cache[cacheKey(difficulty, scope, date)] = entries;
  } catch (e) { /* offline — keep showing cached data */ }
}

function kickFetch(difficulty, scope, date) {
  const key = cacheKey(difficulty, scope, date);
  const now = performance.now();
  if (now - (_lastFetch[key] || -COOLDOWN_MS) < COOLDOWN_MS) return;
  _lastFetch[key] = now;
  fetchBoard(difficulty, scope, date);
}

export function boardAlltime(difficulty) {
  kickFetch(difficulty, 'alltime');
  return _cache[cacheKey(difficulty, 'alltime')] || [];
}

export function boardToday(difficulty) {
  const date = todayStr();
  kickFetch(difficulty, 'today', date);
  return _cache[cacheKey(difficulty, 'today', date)] || [];
}

export function qualifiesForBoard(entries, score, limit = 10) {
  return entries.length < limit || score > entries[entries.length - 1].score;
}

export async function saveScore(difficulty, name, emoji, score) {
  const date = todayStr();
  const entry = { name: name.slice(0, 12), emoji, score, date };
  // Optimistic local update so the UI reflects the save instantly.
  for (const scope of ['alltime', 'today']) {
    const key = cacheKey(difficulty, scope, scope === 'today' ? date : '');
    const list = (_cache[key] || []).concat([entry])
      .sort((a, b) => b.score - a.score).slice(0, 10);
    _cache[key] = list;
  }
  try {
    await fetch(API, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ difficulty, name: entry.name, emoji, score, date }),
    });
  } catch (e) { /* best-effort */ }
}
