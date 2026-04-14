import { NextResponse } from "next/server";
import {
  createResearchNdjsonStreamWithAckValidation,
  parseRequestedMaxSearchTurns,
} from "@/lib/research-api";

export const maxDuration = 300;
export const runtime = "nodejs";

/**
 * Proxies NDJSON from the Python FastAPI `POST /api/research` so the browser
 * only calls same-origin `/api/research-ndjson` (avoids CORS and mixed-content).
 *
 * Validates `max_search_turns` before streaming and verifies the first NDJSON
 * line from Python is `config_ack` with the same value.
 */
function upstreamBase(): string {
  const raw =
    process.env.WEBTHINKER_API_URL ||
    process.env.NEXT_PUBLIC_WEBTHINKER_API_URL ||
    "http://127.0.0.1:8000";
  return raw.replace(/\/$/, "");
}

export async function POST(req: Request) {
  let body: { query?: string; max_search_turns?: unknown };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body" }, { status: 400 });
  }

  const query = String(body.query ?? "").trim();
  if (!query) {
    return NextResponse.json({ detail: "Query cannot be empty." }, { status: 400 });
  }

  const parsed = parseRequestedMaxSearchTurns(body.max_search_turns);
  if (!parsed.ok) {
    return NextResponse.json({ detail: parsed.detail }, { status: 400 });
  }
  const max_search_turns = parsed.value;

  const base = upstreamBase();
  const url = `${base}/api/research`;

  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        max_search_turns,
      }),
    });
  } catch (cause) {
    const msg =
      cause instanceof Error ? cause.message : "Network error reaching backend";
    return NextResponse.json(
      {
        detail: `Cannot reach research API at ${url}. ${msg} — start uvicorn (api.py) or set WEBTHINKER_API_URL.`,
      },
      { status: 502 },
    );
  }

  if (!upstream.ok) {
    const text = await upstream.text().catch(() => "");
    return NextResponse.json(
      {
        detail:
          text?.slice(0, 500) ||
          `Upstream returned ${upstream.status} ${upstream.statusText}`,
      },
      { status: upstream.status >= 400 ? upstream.status : 502 },
    );
  }

  if (!upstream.body) {
    return NextResponse.json(
      { detail: "Upstream returned an empty body." },
      { status: 502 },
    );
  }

  const out = createResearchNdjsonStreamWithAckValidation(
    upstream.body,
    max_search_turns,
  );

  return new Response(out, {
    status: 200,
    headers: {
      "Content-Type": "application/x-ndjson; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}
