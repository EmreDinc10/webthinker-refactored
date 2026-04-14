import { NextResponse } from "next/server";
import {
  createUIMessageStream,
  createUIMessageStreamResponse,
} from "ai";
import {
  createResearchNdjsonStreamWithAckValidation,
  parseRequestedMaxSearchTurns,
} from "@/lib/research-api";

export const maxDuration = 300;
export const runtime = "nodejs";

type IncomingPart = { type: string; text?: string };
type IncomingMessage = { role?: string; parts?: IncomingPart[] };

function lastUserText(messages: IncomingMessage[] | undefined): string {
  if (!messages?.length) return "";
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m?.role !== "user" || !Array.isArray(m.parts)) continue;
    const chunks = m.parts
      .filter((p) => p.type === "text" && typeof p.text === "string")
      .map((p) => p.text!.trim())
      .filter(Boolean);
    if (chunks.length) return chunks.join("\n");
  }
  return "";
}

function chunkText(text: string, size: number): string[] {
  if (!text) return [];
  const out: string[] = [];
  for (let i = 0; i < text.length; i += size) {
    out.push(text.slice(i, i + size));
  }
  return out;
}

export async function POST(req: Request) {
  let body: {
    messages?: IncomingMessage[];
    max_search_turns?: unknown;
  };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body" }, { status: 400 });
  }

  const parsed = parseRequestedMaxSearchTurns(body.max_search_turns);
  if (!parsed.ok) {
    return NextResponse.json({ detail: parsed.detail }, { status: 400 });
  }
  const max_search_turns = parsed.value;

  const query = lastUserText(body.messages).trim();
  if (!query) {
    return NextResponse.json(
      { detail: "Missing user message text." },
      { status: 400 },
    );
  }

  const stream = createUIMessageStream({
    execute: async ({ writer }) => {
      const textId = "report";
      const backend =
        process.env.WEBTHINKER_API_URL?.replace(/\/$/, "") ?? "";

      writer.write({
        type: "data-webthinker",
        data: {
          phase: "start",
          backendConfigured: Boolean(backend),
          max_search_turns,
        },
      });

      if (!backend) {
        writer.write({
          type: "data-webthinker",
          data: { phase: "config_ack", max_search_turns },
        });
        writer.write({
          type: "data-webthinker",
          data: {
            phase: "demo",
            message:
              "Demo mode: set WEBTHINKER_API_URL on Vercel to your FastAPI base (e.g. https://api.example.com) serving POST /api/research.",
          },
        });
        writer.write({ type: "text-start", id: textId });
        const demo = `# Demo report\n\n**Query:** ${query}\n\nThis response is generated locally because \`WEBTHINKER_API_URL\` is not set. Deploy the Python \`api.py\` (Uvicorn) and point Vercel env at that origin to run the real WebThinker agent (plan → search → report).`;
        for (const part of chunkText(demo, 120)) {
          writer.write({ type: "text-delta", id: textId, delta: part });
        }
        writer.write({ type: "text-end", id: textId });
        return;
      }

      let res: Response;
      try {
        res = await fetch(`${backend}/api/research`, {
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
        writer.write({
          type: "error",
          errorText: `Cannot reach research API: ${msg}`,
        });
        return;
      }

      if (!res.ok) {
        const errText = await res.text().catch(() => res.statusText);
        writer.write({
          type: "error",
          errorText: `Backend HTTP ${res.status}: ${errText.slice(0, 500)}`,
        });
        return;
      }

      if (!res.body) {
        writer.write({
          type: "error",
          errorText: "Backend returned an empty body.",
        });
        return;
      }

      const validated = createResearchNdjsonStreamWithAckValidation(
        res.body,
        max_search_turns,
      );
      const reader = validated.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let textStarted = false;

      const ensureTextStart = () => {
        if (!textStarted) {
          writer.write({ type: "text-start", id: textId });
          textStarted = true;
        }
      };

      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";

          for (const line of lines) {
            if (!line.trim()) continue;
            let data: {
              type?: string;
              content?: unknown;
              max_search_turns?: number;
            };
            try {
              data = JSON.parse(line) as {
                type?: string;
                content?: unknown;
                max_search_turns?: number;
              };
            } catch {
              writer.write({
                type: "data-webthinker",
                data: { phase: "parse-error", line: line.slice(0, 200) },
              });
              continue;
            }

            const t = data.type;
            if (t === "config_ack") {
              writer.write({
                type: "data-webthinker",
                data: {
                  phase: "config_ack",
                  max_search_turns:
                    typeof data.max_search_turns === "number"
                      ? data.max_search_turns
                      : max_search_turns,
                },
              });
              continue;
            }

            ensureTextStart();

            if (t === "done") {
              const report = String(data.content ?? "");
              for (const part of chunkText(report, 160)) {
                writer.write({ type: "text-delta", id: textId, delta: part });
              }
            } else if (t === "error") {
              writer.write({
                type: "error",
                errorText: String(data.content ?? "Unknown backend error"),
              });
            } else if (t) {
              writer.write({
                type: "data-webthinker",
                data: { phase: "event", type: t, content: data.content },
              });
            }
          }
        }
      } catch (e) {
        writer.write({
          type: "error",
          errorText:
            e instanceof Error
              ? e.message
              : "Stream error while reading research results.",
        });
      } finally {
        reader.releaseLock();
      }

      if (textStarted) {
        writer.write({ type: "text-end", id: textId });
      }
    },
  });

  return createUIMessageStreamResponse({ stream });
}
