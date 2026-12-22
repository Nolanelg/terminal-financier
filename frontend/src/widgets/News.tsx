import { useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { usePanelSymbol, useTerminal } from "@/state/store";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { ago, ts } from "@/lib/format";

interface Item { id: string; title: string; summary: string; url: string; published: number | null; source: string; source_id: string; category: string; assets?: string[]; countries?: string[]; sectors?: string[]; also?: string[] }
interface Feed { items: Item[]; sources: { id: string; name: string; error?: string }[]; count: number }

const ASSETS = ["", "equities", "rates", "fx", "commodities", "crypto", "macro", "central_banks"];
const COUNTRIES = ["", "US", "EU", "FR", "DE", "UK", "JP", "CN"];
const SECTORS = ["", "Technology", "Financials", "Energy", "Health Care", "Consumer", "Industrials", "Autos", "Real Estate"];

export default function News({ panel }: WidgetProps) {
  const cfg = panel.config ?? {};
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const [symbol] = usePanelSymbol(panel);
  const linked = !!panel.link;
  const [qtext, setQtext] = useState((cfg.q as string) ?? "");
  const [open, setOpen] = useState<string | null>(null);
  const params = new URLSearchParams();
  if (linked) params.set("symbol", symbol);
  for (const k of ["q", "asset", "country", "sector", "source", "category"]) if (cfg[k]) params.set(k, String(cfg[k]));
  if (cfg.gdelt) params.set("gdelt", "true");
  params.set("hours", String(cfg.hours ?? 72));
  const q = useEnv<Feed>(`/api/news?${params}`, { refresh: 180_000 });
  useReportProv(q.data);
  const sel = (k: string, opts: string[], label: string) => (
    <select className="inp" value={String(cfg[k] ?? "")} onChange={(e) => setCfg(panel.i, { [k]: e.target.value })} aria-label={label}>
      {opts.map((o) => <option key={o} value={o}>{o ? o.replace("_", " ") : `${label}: all`}</option>)}
    </select>
  );
  const items = q.data?.data.items ?? [];
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        {linked ? <span className="text-2xs text-dim">Headlines for <span className="sym">{symbol}</span></span> : (
          <>
            <form onSubmit={(e) => { e.preventDefault(); setCfg(panel.i, { q: qtext }); }}>
              <input className="inp w-[120px]" placeholder="keyword…" value={qtext} onChange={(e) => setQtext(e.target.value)} aria-label="Keyword" />
            </form>
            {sel("asset", ASSETS, "Asset")}{sel("country", COUNTRIES, "Country")}
            {cfg.full ? sel("sector", SECTORS, "Sector") : null}
            {cfg.full ? (
              <select className="inp" value={String(cfg.source ?? "")} onChange={(e) => setCfg(panel.i, { source: e.target.value })} aria-label="Source">
                <option value="">Source: all</option>
                {(q.data?.data.sources ?? []).map((s) => <option key={s.id} value={s.id} disabled={!!s.error}>{s.name}{s.error ? " (error)" : ""}</option>)}
              </select>
            ) : null}
            {cfg.full ? <label className="text-2xs text-dim flex items-center gap-1" title="Also search the global GDELT index (needs a keyword)"><input type="checkbox" checked={!!cfg.gdelt} onChange={(e) => setCfg(panel.i, { gdelt: e.target.checked })} />GDELT</label> : null}
          </>
        )}
        <span className="text-2xs text-mute ml-auto">{items.length} items</span>
      </div>
      <div className="flex-1 overflow-auto">
        {q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : items.length === 0 ? <div className="empty">No headline matches these filters.</div> : (
          items.map((n) => (
            <article key={n.id} className="px-2 py-[3px] border-b border-[#14161a] hover:bg-[#0f1216] cursor-pointer" onClick={() => setOpen(open === n.id ? null : n.id)}>
              <div className="flex items-baseline gap-2">
                <span className="num text-2xs text-amber w-[38px] flex-none" title={ts(n.published)}>{n.published ? ago(n.published).replace(" ago", "") : "—"}</span>
                <span className="text-fg text-[12px] leading-4 flex-1">{n.title}</span>
              </div>
              <div className="flex gap-1 pl-[46px] items-center text-2xs text-mute">
                <span className="text-dim">{n.source}</span>
                {n.also && <span title={n.also.join(", ")}>+{n.also.length}</span>}
                {(n.assets ?? []).slice(0, 3).map((a) => <span key={a} className="chip">{a.replace("_", " ")}</span>)}
                {(n.countries ?? []).slice(0, 3).map((c) => <span key={c} className="chip text-info border-[#1d3a5a]">{c}</span>)}
              </div>
              {open === n.id && (
                <div className="pl-[46px] pt-1 text-xs text-dim">
                  {n.summary ? <p className="leading-4 mb-1">{n.summary}</p> : <p className="text-mute">No summary provided by the publisher feed.</p>}
                  <a href={n.url} target="_blank" rel="noreferrer" className="text-cyan hover:underline" onClick={(e) => e.stopPropagation()}>Read on {n.source} ↗</a>
                  <span className="text-mute ml-2">{ts(n.published)}</span>
                </div>
              )}
            </article>
          ))
        )}
      </div>
    </div>
  );
}
