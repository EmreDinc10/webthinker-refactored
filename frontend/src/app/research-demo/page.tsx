"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport } from "ai";
import type { UIMessage } from "ai";
import { useEffect, useMemo, useRef, useState } from "react";
import { MarkdownReport } from "@/components/MarkdownReport";
import { ChevronDown, Square, ArrowUp, Link2 } from "lucide-react";
import Link from "next/link";
import {
  initialMaxWebSearchTurns,
  MAX_WEB_SEARCH_TURNS_UI,
  MIN_WEB_SEARCH_TURNS_UI,
} from "@/lib/research-ui-defaults";

type WebthinkerData =
  | { phase: "start"; backendConfigured: boolean; max_search_turns?: number }
  | { phase: "config_ack"; max_search_turns: number }
  | { phase: "demo"; message: string }
  | { phase: "event"; type: string; content: unknown }
  | { phase: "parse-error"; line: string };

function isWebthinkerData(x: unknown): x is WebthinkerData {
  return (
    typeof x === "object" &&
    x !== null &&
    "phase" in x &&
    typeof (x as { phase: string }).phase === "string"
  );
}

function textFromParts(parts: UIMessage["parts"] | undefined): string {
  if (!parts?.length) return "";
  return parts
    .filter((p): p is { type: "text"; text: string } => p.type === "text")
    .map((p) => p.text)
    .join("");
}

function eventsFromParts(parts: UIMessage["parts"] | undefined): {
  type: string;
  content: string;
}[] {
  if (!parts?.length) return [];
  const out: { type: string; content: string }[] = [];
  for (const p of parts) {
    if (!p.type.startsWith("data-")) continue;
    const dataPart = p as { type: string; data: unknown };
    if (!isWebthinkerData(dataPart.data)) continue;
    const d = dataPart.data;
    if (d.phase === "event" && d.type) {
      out.push({
        type: d.type,
        content:
          typeof d.content === "string"
            ? d.content
            : JSON.stringify(d.content),
      });
    }
  }
  return out;
}

function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 px-1 py-2" aria-label="Generating">
      <span className="h-2 w-2 animate-bounce rounded-full bg-zinc-400 [animation-delay:-0.3s]" />
      <span className="h-2 w-2 animate-bounce rounded-full bg-zinc-400 [animation-delay:-0.15s]" />
      <span className="h-2 w-2 animate-bounce rounded-full bg-zinc-400" />
    </div>
  );
}

export default function ResearchDemoPage() {
  const [input, setInput] = useState(
    "What are the main risks of agentic web search systems?",
  );
  const [maxSearchTurns, setMaxSearchTurns] = useState(
    initialMaxWebSearchTurns,
  );
  const [budgetError, setBudgetError] = useState<string | null>(null);
  /** Set in handleSubmit to the budget used for the in-flight request (read in onData). */
  const sentBudgetRef = useRef<number | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const transport = useMemo(
    () =>
      new DefaultChatTransport({
        api: "/api/research-webthinker",
        body: { max_search_turns: maxSearchTurns },
      }),
    [maxSearchTurns],
  );

  const { messages, sendMessage, status, error, stop } = useChat({
    transport,
    onData: (part) => {
      if (part.type !== "data-webthinker") return;
      const d = part.data;
      if (
        typeof d === "object" &&
        d !== null &&
        "phase" in d &&
        (d as { phase: string }).phase === "config_ack" &&
        "max_search_turns" in d
      ) {
        const v = (d as { max_search_turns: unknown }).max_search_turns;
        const expected = sentBudgetRef.current;
        if (expected !== null && v !== expected) {
          setBudgetError(
            `Search budget mismatch: expected ${expected}, server confirmed ${String(v)}.`,
          );
          stop();
        }
      }
    },
  });

  const busy = status === "streaming" || status === "submitted";

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages, status, busy]);

  const last = messages[messages.length - 1];
  const showTyping =
    busy &&
    last?.role === "assistant" &&
    !textFromParts(last.parts)?.trim() &&
    eventsFromParts(last.parts).length === 0;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || busy) return;
    setBudgetError(null);
    sentBudgetRef.current = maxSearchTurns;
    void sendMessage({ text: input.trim() });
    setInput("");
  };

  return (
    <div className="flex h-dvh flex-col bg-zinc-50 text-zinc-900 dark:bg-[#212121] dark:text-[#ececec]">
      {/* Top bar — ChatGPT-style minimal chrome */}
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-zinc-200/80 bg-zinc-50/95 px-3 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#212121]/95">
        <div className="flex min-w-0 items-center gap-2 pl-1">
          <span className="truncate text-sm font-medium tracking-tight text-zinc-800 dark:text-[#ececec]">
            WebThinker
          </span>
          <span className="hidden rounded-md border border-zinc-200 bg-zinc-100 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-zinc-500 sm:inline dark:border-white/10 dark:bg-white/5 dark:text-zinc-400">
            Research
          </span>
        </div>
        <div className="flex max-w-[min(100%,20rem)] flex-1 flex-wrap items-center justify-end gap-2 sm:max-w-none">
          <label className="flex items-center gap-1.5 text-[11px] text-zinc-500 dark:text-zinc-500">
            <span className="hidden whitespace-nowrap sm:inline">Max web searches</span>
            <span className="whitespace-nowrap sm:hidden">Searches</span>
            <input
              type="number"
              min={MIN_WEB_SEARCH_TURNS_UI}
              max={MAX_WEB_SEARCH_TURNS_UI}
              value={maxSearchTurns}
              disabled={busy}
              onChange={(e) => {
                const v = parseInt(e.target.value, 10);
                if (Number.isNaN(v)) return;
                setMaxSearchTurns(
                  Math.min(
                    MAX_WEB_SEARCH_TURNS_UI,
                    Math.max(MIN_WEB_SEARCH_TURNS_UI, v),
                  ),
                );
              }}
              className="w-11 rounded border border-zinc-200 bg-white px-1 py-0.5 text-center text-[11px] text-zinc-800 tabular-nums outline-none focus:border-zinc-400 dark:border-white/10 dark:bg-[#2f2f2f] dark:text-zinc-200"
            />
          </label>
          <input
            type="range"
            min={MIN_WEB_SEARCH_TURNS_UI}
            max={MAX_WEB_SEARCH_TURNS_UI}
            value={maxSearchTurns}
            disabled={busy}
            onChange={(e) =>
              setMaxSearchTurns(parseInt(e.target.value, 10) || 1)
            }
            className="h-1.5 w-20 cursor-pointer accent-zinc-800 sm:w-28 dark:accent-zinc-200"
            aria-label="Max web searches"
          />
          <Link
            href="/"
            className="rounded-lg px-2.5 py-1.5 text-xs text-zinc-600 transition-colors hover:bg-zinc-200/80 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-white/5 dark:hover:text-zinc-200"
          >
            Home
          </Link>
        </div>
      </header>

      {/* Thread */}
      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-y-auto scroll-smooth"
      >
        <div className="mx-auto w-full max-w-[48rem] px-4 pb-40 pt-6 sm:px-6">
          {messages.length === 0 && !error && (
            <div className="mx-auto max-w-lg pt-16 text-center">
              <h1 className="text-2xl font-semibold tracking-tight text-zinc-800 dark:text-white sm:text-3xl">
                What should we research?
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
                Streams plan and web actions from your Python agent when{" "}
                <code className="rounded bg-zinc-200/80 px-1 py-0.5 text-[12px] dark:bg-white/10">
                  WEBTHINKER_API_URL
                </code>{" "}
                is set; otherwise a short local demo runs.
              </p>
            </div>
          )}

          {error ? (
            <div
              role="alert"
              className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-200"
            >
              {error.message}
            </div>
          ) : null}

          {budgetError ? (
            <div
              role="alert"
              className="mb-6 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-200"
            >
              {budgetError}
            </div>
          ) : null}

          <div className="flex flex-col gap-2">
            {messages.map((m) => {
              if (m.role === "user") {
                const t = textFromParts(m.parts);
                return (
                  <div key={m.id} className="flex justify-end py-3">
                    <div className="max-w-[min(100%,36rem)] rounded-[1.25rem] bg-zinc-200 px-4 py-2.5 text-[15px] leading-relaxed text-zinc-900 dark:bg-[#2f2f2f] dark:text-[#ececec]">
                      {t}
                    </div>
                  </div>
                );
              }

              if (m.role === "assistant") {
                const body = textFromParts(m.parts);
                const events = eventsFromParts(m.parts);
                return (
                  <div key={m.id} className="py-3">
                    {events.length > 0 ? (
                      <details
                        open
                        className="group mb-4 overflow-hidden rounded-xl border border-zinc-200/90 bg-white/60 dark:border-white/[0.06] dark:bg-[#2f2f2f]/40"
                      >
                        <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 text-xs font-medium text-zinc-600 outline-none transition-colors hover:bg-zinc-100/80 dark:text-zinc-400 dark:hover:bg-white/[0.04] [&::-webkit-details-marker]:hidden">
                          <ChevronDown className="h-3.5 w-3.5 shrink-0 transition-transform group-open:rotate-180" />
                          Research activity
                          <span className="ml-auto tabular-nums text-zinc-400 dark:text-zinc-500">
                            {events.length}
                          </span>
                        </summary>
                        <ul className="max-h-48 space-y-1 overflow-y-auto border-t border-zinc-200/80 px-3 py-2 text-[13px] leading-snug text-zinc-600 dark:border-white/[0.06] dark:text-zinc-400">
                          {events.map((ev, i) => (
                            <li
                              key={`${m.id}-${i}`}
                              className="border-l-2 border-zinc-300 pl-2.5 dark:border-zinc-600"
                            >
                              <span className="font-mono text-[11px] text-zinc-500 dark:text-zinc-500">
                                {ev.type}
                              </span>
                              <p className="mt-0.5 line-clamp-3 text-zinc-700 dark:text-zinc-300">
                                {ev.content}
                              </p>
                            </li>
                          ))}
                        </ul>
                      </details>
                    ) : null}

                    {body ? (
                      <article className="prose prose-zinc max-w-none text-[15px] leading-7 dark:prose-invert prose-p:my-3 prose-headings:my-4 prose-headings:font-semibold prose-li:my-0.5 prose-pre:rounded-lg prose-pre:bg-zinc-900 prose-pre:text-zinc-100 dark:prose-pre:bg-black/40">
                        <MarkdownReport>{body}</MarkdownReport>
                      </article>
                    ) : null}
                  </div>
                );
              }

              return null;
            })}
          </div>

          {showTyping ? (
            <div className="py-2">
              <TypingIndicator />
            </div>
          ) : null}
        </div>
      </div>

      {/* Composer — fixed bottom, ChatGPT-style pill */}
      <div className="shrink-0 border-t border-zinc-200/90 bg-zinc-50/95 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#212121]/95">
        <form
          onSubmit={handleSubmit}
          className="mx-auto flex w-full max-w-[48rem] items-end gap-2 rounded-[1.35rem] border border-zinc-200 bg-white px-2 py-1.5 shadow-sm dark:border-white/10 dark:bg-[#2f2f2f]"
        >
          <textarea
            rows={1}
            value={input}
            disabled={busy}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit(e as unknown as React.FormEvent);
              }
            }}
            placeholder="Message WebThinker…"
            className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-3 py-2.5 text-[15px] leading-relaxed text-zinc-900 placeholder:text-zinc-400 outline-none disabled:opacity-60 dark:text-[#ececec] dark:placeholder:text-zinc-500"
          />
          {busy ? (
            <button
              type="button"
              onClick={() => stop()}
              title="Stop"
              className="mb-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-zinc-200 text-zinc-600 transition-colors hover:bg-zinc-100 dark:border-white/10 dark:text-zinc-300 dark:hover:bg-white/10"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              title="Send"
              className="mb-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-white transition-opacity disabled:opacity-30 dark:bg-[#ececec] dark:text-zinc-900"
            >
              <ArrowUp className="h-5 w-5" strokeWidth={2.25} />
            </button>
          )}
        </form>
        <p className="mx-auto mt-2 flex max-w-[48rem] items-center justify-center gap-1 text-center text-[11px] text-zinc-400 dark:text-zinc-600">
          <Link2 className="h-3 w-3 shrink-0" />
          <span>
            API route{" "}
            <code className="rounded bg-zinc-200/80 px-1 dark:bg-white/5">
              /api/research-webthinker
            </code>
          </span>
        </p>
      </div>
    </div>
  );
}
