"use client";

import { useState, useEffect, useRef } from "react";
import {
  Loader2,
  ArrowUp,
  User,
  LogOut,
  LogIn,
  ChevronDown,
} from "lucide-react";
import { MarkdownReport } from "@/components/MarkdownReport";
import { signIn, signOut, useSession } from "next-auth/react";
import Link from "next/link";
import {
  initialMaxWebSearchTurns,
  MAX_WEB_SEARCH_TURNS_UI,
  MIN_WEB_SEARCH_TURNS_UI,
} from "@/lib/research-ui-defaults";

export default function DeepResearchInterface() {
  const { data: session } = useSession();
  const [query, setQuery] = useState("");
  const [maxWebSearchTurns, setMaxWebSearchTurns] = useState(
    initialMaxWebSearchTurns,
  );
  const [isSearching, setIsSearching] = useState(false);
  const [stage, setStage] = useState<"idle" | "researching" | "completed" | "error">("idle");
  const [report, setReport] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [events, setEvents] = useState<{ id: number; type: string; content: string }[]>([]);
  const [submittedQuery, setSubmittedQuery] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [events, report, stage, isSearching]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim() || isSearching) return;

    const q = query.trim();
    setSubmittedQuery(q);
    setStage("researching");
    setIsSearching(true);
    setReport("");
    setErrorMessage("");
    setEvents([]);

    const sentSearchBudget = maxWebSearchTurns;

    try {
      const response = await fetch("/api/research-ndjson", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: q,
          max_search_turns: sentSearchBudget,
        }),
      });

      if (!response.ok) {
        let errStr = "Request failed (" + response.status + ")";
        try {
          const errData = (await response.json()) as {
            detail?: string;
            error?: string;
          };
          if (errData?.detail) errStr = errData.detail;
          else if (errData?.error) errStr = errData.error;
        } catch {
          try {
            errStr = (await response.text()).slice(0, 400) || errStr;
          } catch {
            /* ignore */
          }
        }
        throw new Error(errStr);
      }

      if (!response.body) throw new Error("No response stream");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let eventIdCounter = 0;
      let configAckVerified = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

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
          } catch (parseErr) {
            console.error("NDJSON parse:", parseErr);
            continue;
          }

          if (!configAckVerified) {
            if (data.type !== "config_ack") {
              throw new Error(
                "Backend did not confirm the search budget before streaming events. Expected a config_ack line first.",
              );
            }
            if (data.max_search_turns !== sentSearchBudget) {
              throw new Error(
                `Search budget mismatch: you sent ${sentSearchBudget}, backend confirmed ${String(data.max_search_turns)}.`,
              );
            }
            configAckVerified = true;
            continue;
          }

          if (data.type === "done") {
            setReport(String(data.content ?? ""));
            setStage("completed");
          } else if (data.type === "error") {
            throw new Error(String(data.content || "Stream error"));
          } else if (data.type) {
            setEvents((prev) => [
              ...prev,
              {
                id: eventIdCounter++,
                type: data.type,
                content: String(data.content ?? ""),
              },
            ]);
          }
        }
      }

      if (!configAckVerified) {
        throw new Error(
          "Stream ended before the backend confirmed the search budget (config_ack).",
        );
      }

      setStage((prev) => (prev === "researching" ? "completed" : prev));
    } catch (error: unknown) {
      console.error("Research failed:", error);
      setErrorMessage(error instanceof Error ? error.message : "Unknown error");
      setStage("error");
    } finally {
      setIsSearching(false);
    }
  };

  const hasThread = stage !== "idle" || submittedQuery.length > 0;

  return (
    <div className="flex h-dvh flex-col bg-zinc-50 text-zinc-900 dark:bg-[#212121] dark:text-[#ececec]">
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-zinc-200/80 bg-zinc-50/95 px-3 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#212121]/95">
        <div className="flex items-center gap-2 pl-1">
          <span className="text-sm font-medium tracking-tight text-zinc-800 dark:text-[#ececec]">
            WebThinker
          </span>
          <span className="hidden rounded-md border border-zinc-200 bg-zinc-100 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-zinc-500 sm:inline dark:border-white/10 dark:bg-white/5 dark:text-zinc-400">
            Deep research
          </span>
        </div>
        <div className="flex items-center gap-1">
          <Link
            href="/research-demo"
            className="rounded-lg px-2.5 py-1.5 text-xs text-zinc-600 transition-colors hover:bg-zinc-200/80 dark:text-zinc-400 dark:hover:bg-white/5"
          >
            AI SDK
          </Link>
          <span
            className="hidden max-w-[200px] truncate text-[10px] text-zinc-400 sm:inline dark:text-zinc-600"
            title="Home uses same-origin /api/research-ndjson → WEBTHINKER_API_URL (server)"
          >
            API: /api/research-ndjson
          </span>
          {session ? (
            <div className="ml-1 flex items-center gap-2 border-l border-zinc-200 pl-2 dark:border-white/10">
              {session.user?.image ? (
                <img src={session.user.image} alt="" className="h-7 w-7 rounded-full" />
              ) : (
                <User className="h-4 w-4 text-zinc-400" />
              )}
              <button
                type="button"
                onClick={() => signOut()}
                className="rounded-lg p-1.5 text-zinc-500 hover:bg-zinc-200/80 hover:text-zinc-800 dark:hover:bg-white/5 dark:hover:text-zinc-200"
                title="Sign out"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => signIn("google")}
              className="ml-1 flex items-center gap-1 rounded-lg bg-zinc-900 px-2.5 py-1.5 text-xs font-medium text-white dark:bg-[#ececec] dark:text-zinc-900"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign in
            </button>
          )}
        </div>
      </header>

      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-y-auto scroll-smooth"
      >
        <div className="mx-auto w-full max-w-[48rem] px-4 pb-40 pt-6 sm:px-6">
          {!hasThread && (
            <div className="mx-auto max-w-lg pt-16 text-center">
              <h1 className="text-2xl font-semibold tracking-tight text-zinc-800 dark:text-white sm:text-3xl">
                What do you want to research?
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-zinc-500 dark:text-zinc-400">
                Requests go to{" "}
                <code className="rounded bg-zinc-200/80 px-1 py-0.5 text-[12px] dark:bg-white/10">
                  /api/research-ndjson
                </code>{" "}
                (Next.js), which calls your Python API. Set{" "}
                <code className="rounded bg-zinc-200/80 px-1 py-0.5 text-[12px] dark:bg-white/10">
                  WEBTHINKER_API_URL
                </code>{" "}
                in{" "}
                <code className="rounded bg-zinc-200/80 px-1 py-0.5 text-[12px] dark:bg-white/10">
                  frontend/.env.local
                </code>{" "}
                (e.g. <code className="text-[12px]">http://127.0.0.1:8000</code>) and run{" "}
                <code className="text-[12px]">uvicorn api:app</code> from the repo root.
              </p>
            </div>
          )}

          {submittedQuery ? (
            <div className="flex justify-end py-3">
              <div className="max-w-[min(100%,36rem)] rounded-[1.25rem] bg-zinc-200 px-4 py-2.5 text-[15px] leading-relaxed text-zinc-900 dark:bg-[#2f2f2f] dark:text-[#ececec]">
                {submittedQuery}
              </div>
            </div>
          ) : null}

          {stage === "researching" && (
            <div className="py-2">
              {events.length === 0 ? (
                <div className="flex items-center gap-2 text-sm text-zinc-500 dark:text-zinc-400">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Connecting…
                </div>
              ) : (
                <details
                  open
                  className="group overflow-hidden rounded-xl border border-zinc-200/90 bg-white/60 dark:border-white/[0.06] dark:bg-[#2f2f2f]/40"
                >
                  <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 text-xs font-medium text-zinc-600 dark:text-zinc-400 [&::-webkit-details-marker]:hidden">
                    <ChevronDown className="h-3.5 w-3.5 shrink-0 transition-transform group-open:rotate-180" />
                    Research activity
                  </summary>
                  <ul className="max-h-52 space-y-1 overflow-y-auto border-t border-zinc-200/80 px-3 py-2 text-[13px] dark:border-white/[0.06]">
                    {events.map((ev, idx) => {
                      const isLast = idx === events.length - 1;
                      return (
                        <li
                          key={ev.id}
                          className="border-l-2 border-zinc-300 pl-2.5 dark:border-zinc-600"
                        >
                          <span className="font-mono text-[11px] text-zinc-500">
                            {ev.type}
                            {isLast ? (
                              <Loader2 className="ml-1 inline h-3 w-3 animate-spin align-middle" />
                            ) : null}
                          </span>
                          <p className="mt-0.5 line-clamp-4 text-zinc-700 dark:text-zinc-300">
                            {ev.type === "thinking" ? (
                              <span className="prose prose-sm dark:prose-invert">
                                <MarkdownReport>{ev.content}</MarkdownReport>
                              </span>
                            ) : (
                              ev.content
                            )}
                          </p>
                        </li>
                      );
                    })}
                  </ul>
                </details>
              )}
            </div>
          )}

          {(stage === "completed" || stage === "error") && (
            <div className="py-4">
              {stage === "error" ? (
                <div
                  role="alert"
                  className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/25 dark:bg-red-500/10 dark:text-red-200"
                >
                  {errorMessage}
                </div>
              ) : (
                <article className="prose prose-zinc max-w-none text-[15px] leading-7 dark:prose-invert prose-p:my-3 prose-headings:my-4 prose-headings:font-semibold prose-li:my-0.5 prose-pre:rounded-lg prose-pre:bg-zinc-900 prose-pre:text-zinc-100 dark:prose-pre:bg-black/40">
                  {report ? (
                    <MarkdownReport>{report}</MarkdownReport>
                  ) : (
                    <p className="text-zinc-500">No report body returned.</p>
                  )}
                </article>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="shrink-0 border-t border-zinc-200/90 bg-zinc-50/95 px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#212121]/95">
        <div className="mx-auto mb-2 flex w-full max-w-[48rem] flex-wrap items-center justify-between gap-2 px-1">
          <label className="flex items-center gap-2 text-[12px] text-zinc-600 dark:text-zinc-400">
            <span className="whitespace-nowrap">Max web searches</span>
            <input
              type="number"
              min={MIN_WEB_SEARCH_TURNS_UI}
              max={MAX_WEB_SEARCH_TURNS_UI}
              value={maxWebSearchTurns}
              disabled={isSearching}
              onChange={(e) => {
                const v = parseInt(e.target.value, 10);
                if (Number.isNaN(v)) return;
                setMaxWebSearchTurns(
                  Math.min(
                    MAX_WEB_SEARCH_TURNS_UI,
                    Math.max(MIN_WEB_SEARCH_TURNS_UI, v),
                  ),
                );
              }}
              className="w-14 rounded-md border border-zinc-200 bg-white px-2 py-1 text-center text-[12px] tabular-nums text-zinc-900 outline-none focus:border-zinc-400 dark:border-white/10 dark:bg-[#2f2f2f] dark:text-zinc-100"
            />
          </label>
          <input
            type="range"
            min={MIN_WEB_SEARCH_TURNS_UI}
            max={MAX_WEB_SEARCH_TURNS_UI}
            value={maxWebSearchTurns}
            disabled={isSearching}
            onChange={(e) =>
              setMaxWebSearchTurns(parseInt(e.target.value, 10) || 1)
            }
            className="h-1.5 w-[min(100%,12rem)] flex-1 cursor-pointer accent-zinc-800 dark:accent-zinc-200"
            aria-label="Max web searches"
          />
        </div>
        <form
          onSubmit={handleSearch}
          className="mx-auto flex w-full max-w-[48rem] items-end gap-2 rounded-[1.35rem] border border-zinc-200 bg-white px-2 py-1.5 shadow-sm dark:border-white/10 dark:bg-[#2f2f2f]"
        >
          <textarea
            rows={1}
            value={query}
            disabled={isSearching}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void handleSearch(e as unknown as React.FormEvent);
              }
            }}
            placeholder="Ask for research…"
            className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-3 py-2.5 text-[15px] leading-relaxed text-zinc-900 placeholder:text-zinc-400 outline-none disabled:opacity-60 dark:text-[#ececec] dark:placeholder:text-zinc-500"
          />
          {isSearching ? (
            <button
              type="button"
              disabled
              className="mb-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-zinc-200 opacity-50 dark:border-white/10"
              title="Running…"
            >
              <Loader2 className="h-4 w-4 animate-spin" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!query.trim()}
              title="Send"
              className="mb-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-white transition-opacity disabled:opacity-30 dark:bg-[#ececec] dark:text-zinc-900"
            >
              <ArrowUp className="h-5 w-5" strokeWidth={2.25} />
            </button>
          )}
        </form>
      </div>
    </div>
  );
}
