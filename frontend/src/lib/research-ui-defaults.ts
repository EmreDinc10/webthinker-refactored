/** Hard cap for `web_search` budget sent to the Python agent (matches orchestrator expectations). */
export const MAX_WEB_SEARCH_TURNS_UI = 40;

export const MIN_WEB_SEARCH_TURNS_UI = 1;

/** UI default when env is unset (backend `MAX_SEARCH_TURNS` is still 35 if API omits the field). */
export const DEFAULT_WEB_SEARCH_TURNS_UI = 8;

export function initialMaxWebSearchTurns(): number {
  const raw = process.env.NEXT_PUBLIC_DEFAULT_MAX_SEARCH_TURNS;
  if (!raw) return DEFAULT_WEB_SEARCH_TURNS_UI;
  const n = parseInt(raw, 10);
  if (Number.isNaN(n)) return DEFAULT_WEB_SEARCH_TURNS_UI;
  return Math.min(
    MAX_WEB_SEARCH_TURNS_UI,
    Math.max(MIN_WEB_SEARCH_TURNS_UI, n),
  );
}
