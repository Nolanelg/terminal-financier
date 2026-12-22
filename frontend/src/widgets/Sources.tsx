import type { WidgetProps } from "./registry";
import { useApi } from "@/lib/hooks";
import { ErrorState, Loading } from "@/components/ui/States";
import { ago } from "@/lib/format";
import { api } from "@/lib/api";
import { useQueryClient } from "@tanstack/react-query";

interface Src { details?: string[]; feeds_ok?: number; feeds_total?: number; id: string; name: string; category: string; url: string; key_env: string | null; key_required: boolean; configured: boolean; timeliness: string; coverage: string; limits: string; terms: string; calls: number; failures: number; last_ok: string | null; last_error: string | null; last_error_at: string | null; avg_latency_ms: number | null; health: string }

const H: Record<string, string> = { ok: "up", error: "down", unavailable: "down", limited: "text-warn", partial: "text-warn", idle: "text-mute", not_configured: "text-mute" };
const LABEL: Record<string, string> = { limited: "rate-limited", partial: "partial" };

export default function Sources(_: WidgetProps) {
  const q = useApi<Src[]>("/api/sources", 15_000);
  const qc = useQueryClient();
  if (q.isLoading) return <Loading />;
  if (q.isError) return <ErrorState error={q.error} />;
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <span className="text-2xs text-dim">Health since server start. Idle = not called yet in this session.</span>
        <button className="btn ml-auto" onClick={async () => { await api.post("/api/cache/clear", {}); qc.invalidateQueries(); }} title="Drop cached data and refetch everything">Clear cache</button>
      </div>
      <div className="flex-1 overflow-auto">
        {q.data!.map((s) => (
          <div key={s.id} className="px-2 py-1 border-b border-line text-xs">
            <div className="flex items-center gap-2">
              <span className={`dot ${s.health === "ok" ? "st-ok" : s.health === "error" || s.health === "unavailable" ? "st-error" : s.health === "limited" || s.health === "partial" ? "st-delayed" : "st-not_configured"}`} />
              <span className="text-fg font-medium">{s.name}</span>
              <span className="chip">{s.category}</span><span className="chip">{s.timeliness}</span>
              {s.key_env && <span className={`chip ${s.configured ? "text-up" : "text-mute"}`} title={`Env var ${s.key_env}`}>{s.configured ? "key ✓" : s.key_required ? "KEY REQUIRED" : "key optional"}</span>}
              <span className={`ml-auto uppercase text-2xs ${H[s.health] ?? ""}`}>{LABEL[s.health] ?? s.health.replace("_", " ")}{s.feeds_total ? ` ${s.feeds_ok}/${s.feeds_total} feeds` : ""}</span>
            </div>
            <div className="text-dim text-[11px]">{s.coverage}</div>
            <div className="text-mute text-2xs">Limits: {s.limits} {s.terms && `· Terms: ${s.terms}`}</div>
            <div className="text-2xs num text-mute">calls {s.calls} · failures {s.failures} {s.avg_latency_ms != null && `· avg ${s.avg_latency_ms} ms`} {s.last_ok && `· last OK ${ago(s.last_ok)}`}
              {s.url && <a className="text-cyan ml-2" href={s.url} target="_blank" rel="noreferrer">site ↗</a>}</div>
            {s.health === "unavailable" && <div className="text-2xs text-down">This site refuses access to the terminal (HTTP 403): its data are unavailable.</div>}
            {s.health === "limited" && <div className="text-2xs text-warn">Free-tier rate limit reached (HTTP 429): the source works, requests are spaced out automatically.</div>}
            {s.details?.map((d) => <div key={d} className="text-2xs text-down truncate" title={d}>✕ {d}</div>)}
            {s.last_error && !s.details?.length && s.health !== "ok" && <div className="text-2xs text-down truncate" title={s.last_error}>last error {ago(s.last_error_at)}: {s.last_error}</div>}
          </div>
        ))}
      </div>
    </div>
  );
}
