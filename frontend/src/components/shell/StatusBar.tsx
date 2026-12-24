import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useApi } from "@/lib/hooks";
import { useTerminal } from "@/state/store";

interface Src { details?: string[]; id: string; name: string; health: string; calls: number; failures: number; last_error?: string }

// These two seed the DCF inputs: reloading them would erase what the user is typing in the Valuation panel.
const NO_RELOAD = /^\/api\/(health$|equity\/[^/]+\/(profile|financials))/;

export function StatusBar() {
  const src = useApi<Src[]>("/api/sources", 30_000);
  const health = useApi<{ status: string; cache: { hits: number; misses: number; refreshed?: number } }>("/api/health", 10_000);
  // The API serves slow-moving data at once and refreshes it in the background: reload when newer data has arrived.
  const qc = useQueryClient();
  const refreshed = health.data?.cache.refreshed;
  const seen = useRef<number>();
  useEffect(() => {
    if (seen.current !== undefined && refreshed !== undefined && refreshed !== seen.current) {
      qc.invalidateQueries({ predicate: (q) => !NO_RELOAD.test(String(q.queryKey[0])) });
    }
    if (refreshed !== undefined) seen.current = refreshed;
  }, [refreshed, qc]);
  const links = useTerminal((s) => s.links);
  const setActive = useTerminal((s) => s.setActive);
  const list = src.data ?? [];
  const bad = list.filter((s) => s.health === "error" || s.health === "unavailable");
  const warn = list.filter((s) => s.health === "limited" || s.health === "partial");
  return (
    <div className="flex items-center h-[18px] bg-[#050506] border-t border-line px-2 gap-3 text-2xs text-mute" data-testid="status-bar">
      <span className={health.isError ? "text-down" : "text-up"}>● API {health.isError ? "OFFLINE" : "ONLINE"}</span>
      <button className="hover:text-fg" onClick={() => setActive("alerts")} title={bad.map((b) => `${b.name}: ${b.last_error}`).join("\n")}>
        SOURCES {list.filter((s) => s.health === "ok").length} OK
        {bad.length > 0 && <span className="text-down"> · {bad.length} IN ERROR ({bad.map((b) => b.id).join(", ")})</span>}
        {warn.length > 0 && <span className="text-warn"> · {warn.length} DEGRADED ({warn.map((b) => b.id).join(", ")})</span>}
      </button>
      {health.data && <span>CACHE {health.data.cache.hits}/{health.data.cache.hits + health.data.cache.misses}</span>}
      <span className="flex-1" />
      <span className="flex gap-2">
        {(Object.keys(links) as (keyof typeof links)[]).map((g) => (
          <span key={g} className="flex items-center gap-1"><span className={`link-chip link-${g}`} />{links[g]}</span>
        ))}
      </span>
      <span>Ctrl+K command · Alt+1..9 workspaces · F1-F12 modules · Esc restore</span>
    </div>
  );
}
