import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { WidgetProps } from "./registry";
import { api } from "@/lib/api";
import type { Envelope } from "@/lib/types";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { DataTable } from "@/components/ui/DataTable";
import { Pct } from "@/components/ui/Num";
import { big, fmt, px } from "@/lib/format";
import { useTerminal } from "@/state/store";

interface Row { symbol: string; name: string; exchange: string; currency: string; price: number; change_pct: number; market_cap: number; pe: number; forward_pe: number; pb: number; dividend_yield: number; region: string }
interface Spec { regions: string[]; sectors: string[]; ranges: Record<string, { min?: number | null; max?: number | null }>; sort: string; order: "asc" | "desc"; size: number }

const REGIONS = ["us", "fr", "de", "gb", "it", "es", "nl", "ch", "se", "jp", "hk", "cn", "ca", "au", "in", "br"];
const SECTORS = ["Technology", "Financial Services", "Healthcare", "Consumer Cyclical", "Consumer Defensive", "Energy", "Industrials", "Basic Materials", "Utilities", "Real Estate", "Communication Services"];
const FIELDS: { key: string; label: string; unit: string }[] = [
  { key: "market_cap", label: "Mkt cap", unit: "bn" }, { key: "pe", label: "P/E", unit: "x" }, { key: "ev_ebitda", label: "EV/EBITDA", unit: "x" },
  { key: "pb", label: "P/B", unit: "x" }, { key: "revenue_growth", label: "Rev growth", unit: "%" }, { key: "eps_growth", label: "EPS growth", unit: "%" },
  { key: "roe", label: "ROE", unit: "%" }, { key: "roic", label: "ROIC*", unit: "%" }, { key: "debt_equity", label: "Debt/Eq", unit: "%" },
  { key: "gross_margin", label: "Gross mgn", unit: "%" }, { key: "ebitda_margin", label: "EBITDA mgn", unit: "%" }, { key: "net_margin", label: "Net mgn", unit: "%" },
  { key: "dividend_yield", label: "Div yld", unit: "%" }, { key: "beta", label: "Beta", unit: "" },
];
const DEFAULT: Spec = { regions: ["us"], sectors: [], ranges: { market_cap: { min: 10 }, pe: { max: 25 } }, sort: "market_cap", order: "desc", size: 100 };
/** UI keeps market cap in billions; the API expects units. */
const toApi = (s: Spec): Spec => ({ ...s, ranges: { ...s.ranges, market_cap: { min: s.ranges.market_cap?.min != null ? s.ranges.market_cap.min * 1e9 : null, max: s.ranges.market_cap?.max != null ? s.ranges.market_cap.max * 1e9 : null } } });

export default function Screener(_: WidgetProps) {
  const [spec, setSpec] = useState<Spec>(DEFAULT);
  const [run, setRun] = useState<Spec>(DEFAULT);
  const setLink = useTerminal((s) => s.setLink);
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["screen", run], queryFn: () => api.postEnv<{ total: number; rows: Row[] }>("/api/equity/screener", toApi(run)) });
  const saved = useQuery({ queryKey: ["screens"], queryFn: () => api.get<Record<string, Spec>>("/api/equity/screens/saved") });
  const save = useMutation({ mutationFn: (name: string) => api.put(`/api/equity/screens/saved/${encodeURIComponent(name)}`, spec), onSuccess: () => qc.invalidateQueries({ queryKey: ["screens"] }) });
  useReportProv(q.data as Envelope<unknown> | undefined);
  const setRange = (k: string, side: "min" | "max", v: string) => setSpec((s) => ({ ...s, ranges: { ...s.ranges, [k]: { ...s.ranges[k], [side]: v === "" ? null : Number(v) } } }));
  const toggle = (arr: string[], v: string) => (arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);
  return (
    <div className="flex h-full">
      <div className="w-[250px] flex-none border-r border-line overflow-y-auto p-1.5 space-y-1.5 text-xs">
        <div className="flex gap-1">
          <button className="btn btn-go flex-1" onClick={() => setRun({ ...spec })}>Run screen ▶</button>
          <button className="btn" onClick={() => { const n = prompt("Save screen as"); if (n) save.mutate(n); }}>Save</button>
        </div>
        {saved.data && Object.keys(saved.data).length > 0 && (
          <select className="inp w-full" defaultValue="" onChange={(e) => { const s = saved.data![e.target.value]; if (s) { setSpec(s); setRun(s); } }}>
            <option value="">Saved screens…</option>{Object.keys(saved.data).map((k) => <option key={k}>{k}</option>)}
          </select>
        )}
        <div className="lbl">Country / region</div>
        <div className="flex flex-wrap gap-px">{REGIONS.map((r) => <button key={r} className={`btn !px-1.5 ${spec.regions.includes(r) ? "on" : ""}`} onClick={() => setSpec((s) => ({ ...s, regions: toggle(s.regions, r) }))}>{r}</button>)}</div>
        <div className="lbl">Sector</div>
        <div className="flex flex-wrap gap-px">{SECTORS.map((r) => <button key={r} className={`btn !px-1 !text-[10px] !normal-case ${spec.sectors.includes(r) ? "on" : ""}`} onClick={() => setSpec((s) => ({ ...s, sectors: toggle(s.sectors, r) }))}>{r}</button>)}</div>
        <div className="lbl">Ranges (min / max)</div>
        {FIELDS.map((f) => (
          <div key={f.key} className="flex items-center gap-1">
            <span className="w-[72px] text-dim">{f.label}</span>
            <input className="inp w-[62px]" type="number" step="any" value={spec.ranges[f.key]?.min ?? ""} onChange={(e) => setRange(f.key, "min", e.target.value)} aria-label={`${f.label} min`} />
            <input className="inp w-[62px]" type="number" step="any" value={spec.ranges[f.key]?.max ?? ""} onChange={(e) => setRange(f.key, "max", e.target.value)} aria-label={`${f.label} max`} />
            <span className="text-mute text-2xs">{f.unit}</span>
          </div>
        ))}
        <div className="flex items-center gap-1">
          <span className="lbl">Sort</span>
          <select className="inp flex-1" value={spec.sort} onChange={(e) => setSpec((s) => ({ ...s, sort: e.target.value }))}>{FIELDS.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}</select>
          <select className="inp" value={spec.order} onChange={(e) => setSpec((s) => ({ ...s, order: e.target.value as "asc" | "desc" }))}><option value="desc">desc</option><option value="asc">asc</option></select>
        </div>
        <div className="disclaimer">Filters use the vendor's screening database (LTM); the P/E columns show the live quote's trailing/forward P/E, which can differ (e.g. different EPS basis). Market cap in local currency (bn). *ROIC ≈ return on total capital. Companies lacking a filtered field are excluded.</div>
      </div>
      <div className="flex-1 flex flex-col min-w-0">
        <div className="px-2 h-[18px] text-2xs text-dim border-b border-line flex items-center">{q.data ? `${q.data.data.total.toLocaleString()} matches · showing ${q.data.data.rows.length}` : ""}</div>
        <div className="flex-1 overflow-auto">
          {q.isLoading ? <Loading label="Screening" /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : (
            <DataTable rows={q.data!.data.rows} rowKey={(r) => r.symbol} onRow={(r) => setLink("A", r.symbol)} cols={[
              { key: "symbol", label: "Ticker", align: "l", render: (r) => <span className="sym">{r.symbol}</span> },
              { key: "name", label: "Name", align: "l", render: (r) => <span className="inline-block max-w-[200px] truncate align-bottom">{r.name}</span> },
              { key: "exchange", label: "Exch", align: "l", render: (r) => <span className="text-mute">{r.exchange}</span> },
              { key: "price", label: "Last", render: (r) => <span className="num">{px(r.price)}</span> },
              { key: "change_pct", label: "1D", render: (r) => <Pct v={r.change_pct} /> },
              { key: "market_cap", label: "Mkt cap", render: (r) => <span className="num">{big(r.market_cap, 1)} <span className="text-mute">{r.currency}</span></span> },
              { key: "pe", label: "P/E", render: (r) => <span className="num">{fmt(r.pe, 1)}</span> },
              { key: "forward_pe", label: "Fwd P/E", render: (r) => <span className="num">{fmt(r.forward_pe, 1)}</span> },
              { key: "pb", label: "P/B", render: (r) => <span className="num">{fmt(r.pb, 1)}</span> },
              { key: "dividend_yield", label: "Yld %", render: (r) => <span className="num">{fmt(r.dividend_yield, 2)}</span> },
            ]} />
          )}
        </div>
      </div>
    </div>
  );
}
