import { kv } from "@vercel/kv";

export const config = { runtime: "edge" };

const DIFFICULTIES = new Set(["easy", "medium", "hard", "impossible"]);
const DAILY_TTL_SECONDS = 3 * 24 * 60 * 60; // 3 days — daily boards self-expire

function keyFor(difficulty, scope, date) {
  return scope === "today"
    ? `jungle_scores:${difficulty}:daily:${date}`
    : `jungle_scores:${difficulty}:alltime`;
}

// Members are packed as "name|emoji|date|timestamp" (score lives in the zset
// score slot) so a single sorted set holds everything GET needs to return.
function packMember(name, emoji, date) {
  const safeName = String(name).slice(0, 12).replace(/\|/g, " ");
  return `${safeName}|${emoji}|${date}|${Date.now()}`;
}

function unpackMember(member, score) {
  const [name, emoji, date] = member.split("|");
  return { name, score, emoji: Number(emoji) || 0, date: date || "" };
}

export default async function handler(req) {
  const cors = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  };

  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: cors });
  }

  const url = new URL(req.url);

  if (req.method === "GET") {
    const difficulty = url.searchParams.get("difficulty");
    const scope = url.searchParams.get("scope") === "today" ? "today" : "alltime";
    const date = url.searchParams.get("date") || "";
    if (!DIFFICULTIES.has(difficulty) || (scope === "today" && !date)) {
      return Response.json({ error: "invalid" }, { status: 400, headers: cors });
    }
    const raw = await kv.zrange(keyFor(difficulty, scope, date), 0, 9,
      { rev: true, withScores: true });
    const entries = [];
    for (let i = 0; i < raw.length; i += 2) {
      entries.push(unpackMember(raw[i], Number(raw[i + 1])));
    }
    return Response.json(entries, { headers: cors });
  }

  if (req.method === "POST") {
    const body = await req.json().catch(() => null);
    if (!body || !DIFFICULTIES.has(body.difficulty)
        || typeof body.name !== "string" || !body.name.trim()
        || typeof body.score !== "number"
        || typeof body.date !== "string" || !body.date) {
      return Response.json({ error: "invalid" }, { status: 400, headers: cors });
    }
    const emoji = Number.isInteger(body.emoji) ? body.emoji : 0;
    const member = packMember(body.name, emoji, body.date);

    const allKey = keyFor(body.difficulty, "alltime", "");
    const dayKey = keyFor(body.difficulty, "today", body.date);
    await kv.zadd(allKey, { score: body.score, member });
    await kv.zremrangebyrank(allKey, 0, -11);   // keep top 10
    await kv.zadd(dayKey, { score: body.score, member });
    await kv.zremrangebyrank(dayKey, 0, -11);
    await kv.expire(dayKey, DAILY_TTL_SECONDS);

    return Response.json({ ok: true }, { headers: cors });
  }

  return Response.json({ error: "method not allowed" }, { status: 405, headers: cors });
}
