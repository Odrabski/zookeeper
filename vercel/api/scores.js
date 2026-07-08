import { kv } from "@vercel/kv";

export const config = { runtime: "edge" };

export default async function handler(req) {
  const allowOrigin = "*";
  const cors = {
    "Access-Control-Allow-Origin": allowOrigin,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  };

  if (req.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: cors });
  }

  if (req.method === "GET") {
    // Returns top-10 entries as [{name, score}, ...]
    const raw = await kv.zrange("jungle_scores", 0, 9, { rev: true, withScores: true });
    const entries = [];
    for (let i = 0; i < raw.length; i += 2) {
      entries.push({ name: raw[i], score: Number(raw[i + 1]) });
    }
    return Response.json(entries, { headers: cors });
  }

  if (req.method === "POST") {
    const body = await req.json().catch(() => null);
    if (!body || typeof body.name !== "string" || typeof body.score !== "number") {
      return Response.json({ error: "invalid" }, { status: 400, headers: cors });
    }
    // Store name+timestamp as member so the same player can appear multiple times
    const member = `${body.name}|${Date.now()}`;
    await kv.zadd("jungle_scores", { score: body.score, member });
    // Keep only top 100 entries
    await kv.zremrangebyrank("jungle_scores", 0, -101);
    return Response.json({ ok: true }, { headers: cors });
  }

  return Response.json({ error: "method not allowed" }, { status: 405, headers: cors });
}
