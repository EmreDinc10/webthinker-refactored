import {
  MAX_WEB_SEARCH_TURNS_UI,
  MIN_WEB_SEARCH_TURNS_UI,
} from "@/lib/research-ui-defaults";

export type ParsedMaxSearchTurns =
  | { ok: true; value: number }
  | { ok: false; detail: string };

/**
 * Validates `max_search_turns` from JSON body (Next routes + client expectations).
 */
export function parseRequestedMaxSearchTurns(v: unknown): ParsedMaxSearchTurns {
  if (v === undefined || v === null) {
    return {
      ok: false,
      detail: `max_search_turns is required. Send an integer between ${MIN_WEB_SEARCH_TURNS_UI} and ${MAX_WEB_SEARCH_TURNS_UI}.`,
    };
  }
  if (typeof v !== "number" || !Number.isInteger(v)) {
    return { ok: false, detail: "max_search_turns must be an integer." };
  }
  if (v < MIN_WEB_SEARCH_TURNS_UI || v > MAX_WEB_SEARCH_TURNS_UI) {
    return {
      ok: false,
      detail: `max_search_turns must be between ${MIN_WEB_SEARCH_TURNS_UI} and ${MAX_WEB_SEARCH_TURNS_UI}.`,
    };
  }
  return { ok: true, value: v };
}

/**
 * Re-emits the upstream NDJSON stream only after the first line is `config_ack`
 * with `max_search_turns === expectedMaxSearchTurns`. Otherwise errors the stream.
 */
export function createResearchNdjsonStreamWithAckValidation(
  upstreamBody: ReadableStream<Uint8Array>,
  expectedMaxSearchTurns: number,
): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  const decoder = new TextDecoder();

  return new ReadableStream({
    async start(controller) {
      const reader = upstreamBody.getReader();
      let buffer = "";
      try {
        while (true) {
          const { value, done } = await reader.read();
          buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });

          while (true) {
            const nl = buffer.indexOf("\n");
            if (nl === -1) {
              if (done) {
                controller.error(
                  new Error("Stream ended before a complete config_ack line."),
                );
                return;
              }
              break;
            }

            const line = buffer.slice(0, nl).trim();
            buffer = buffer.slice(nl + 1);
            if (!line) continue;

            let data: { type?: string; max_search_turns?: number };
            try {
              data = JSON.parse(line) as { type?: string; max_search_turns?: number };
            } catch {
              controller.error(new Error("Backend sent invalid JSON in first NDJSON line."));
              return;
            }

            if (data.type !== "config_ack") {
              controller.error(
                new Error(
                  `Backend did not send config_ack first (got ${String(data.type)}).`,
                ),
              );
              return;
            }
            if (data.max_search_turns !== expectedMaxSearchTurns) {
              controller.error(
                new Error(
                  `Search budget mismatch: backend reports ${String(data.max_search_turns)}, expected ${expectedMaxSearchTurns}.`,
                ),
              );
              return;
            }

            controller.enqueue(encoder.encode(line + "\n"));
            if (buffer) controller.enqueue(encoder.encode(buffer));
            while (true) {
              const r = await reader.read();
              if (r.done) break;
              if (r.value?.byteLength) controller.enqueue(r.value);
            }
            controller.close();
            return;
          }

          if (done) {
            controller.error(new Error("Stream ended before config_ack line."));
            return;
          }
        }
      } catch (e) {
        controller.error(e instanceof Error ? e : new Error(String(e)));
      } finally {
        reader.releaseLock();
      }
    },
  });
}
