import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import type { Bar } from "@/lib/types";
import { usePanelSymbol, useTerminal } from "@/state/store";
import { useReportProv } from "@/components/shell/Panel";
import { PriceChart, type Overlay } from "@/components/charts/PriceChart";
import { ErrorState, Loading } from "@/components/ui/States";
import { Seg } from "@/components/ui/Tabs";
import { Pct } from "@/components/ui/Num";
import { enc } from "@/lib/api";
import { fmt, px } from "@/lib/format";
import { PALETTE } from "@/components/charts/EChart";

interface Hist { symbol: string; name: string; currency: string; exchange: string; price: number; bars: Bar[]; stats: Record<string, number | null> }

const RANGES = [
  { id: "1d", label: "1D", interval: "5m" }, { id: "5d", label: "5D", interval: "15m" }, { id: "1mo", label: "1M", interval: "1d" },
  { id: "6mo", label: "6M", interval: "1d" }, { id: "ytd", label: "YTD", interval: "1d" }, { id: "1y", label: "1Y", interval: "1d" },
  { id: "5y", label: "5Y", interval: "1wk" }, { id: "max", label: "MAX", interval: "1mo" },
] as const;

export default function Chart({ panel }: WidgetProps) {
  const [symbol, setSymbol] = usePanelSymbol(panel, (panel.config?.symbol as string) ?? "^GSPC");
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const range = (panel.config?.range as string) ?? "1y";
  const mode = (panel.config?.mode as "candles" | "line" | "area") ?? "candles";
  const cmp = (panel.config?.compare as string[]) ?? [];
  const r = RANGES.find((x) => x.id === range) ?? RANGES[5];
  const [input, setInput] = useState("");
  const q = useEnv<Hist>(`/api/market/history/${enc(symbol)}?range=${r.id}&interval=${r.interval}`, { refresh: r.interval.endsWith("m") ? 60_000 : 300_000 });
  useReportProv(q.data);
  const cq = useEnv<{ dates: number[]; series: Record<string, number[]> }>(cmp.length ? `/api/market/compare?symbols=${[symbol, ...cmp].map(enc).join(",")}&range=${r.id === "1d" || r.id === "5d" ? "1mo" : r.id}` : null);
  const overlays: Overlay[] = useMemo(() => {
    if (!cmp.length || !cq.data) return [];
    const d = cq.data.data;
    return [symbol, ...cmp].filter((s) => d.series[s]).map((s, k) => ({
      name: s, color: k === 0 ? "#ff9e1b" : PALETTE[(k + 1) % PALETTE.length], data: d.dates.map((t, i) => ({ t, v: d.series[s][i] })),
    }));
  }, [cmp, cq.data, symbol]);
  const h = q.data?.data;
  const bars = h?.bars ?? [];
  const first = bars[0]?.c;
  const last = h?.price ?? bars[bars.length - 1]?.c;
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <form onSubmit={(e) => { e.preventDefault(); if (input) { setSymbol(input.toUpperCase()); setInput(""); } }}>
          <input className="inp w-[90px]" placeholder={symbol} value={input} onChange={(e) => setInput(e.target.value)} aria-label="Symbol" />
        </form>
        <Seg opts={RANGES.map((x) => ({ id: x.id, label: x.label }))} value={r.id as string} onChange={(v) => setCfg(panel.i, { range: v })} />
        <Seg opts={[{ id: "candles", label: "OHLC" }, { id: "line", label: "Line" }, { id: "area", label: "Mtn" }]} value={mode} onChange={(v) => setCfg(panel.i, { mode: v })} />
        <form onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); const s = String(f.get("c") || "").toUpperCase().trim(); if (s) setCfg(panel.i, { compare: [...cmp, s].slice(0, 4) }); e.currentTarget.reset(); }}>
          <input name="c" className="inp w-[80px]" placeholder="+ compare" aria-label="Compare with" />
        </form>
        {cmp.map((c) => (
          <button key={c} className="chip hover:text-down" onClick={() => setCfg(panel.i, { compare: cmp.filter((x) => x !== c) })} title="remove">{c} ✕</button>
        ))}
      </div>
      {h && (
        <div className="flex items-center gap-3 px-2 h-[18px] text-xs border-b border-line">
          <span className="text-fg truncate max-w-[220px]">{h.name ?? h.symbol}</span>
          <span className="num text-fg">{px(last)}</span>
          <span className="text-mute">{h.currency}</span>
          <span className="text-mute">Range</span><Pct v={first ? (last / first - 1) * 100 : null} />
          {h.stats?.vol_1y != null && <span className="text-mute">Vol <span className="num text-dim">{fmt(h.stats.vol_1y, 1)}%</span></span>}
          {h.stats?.rsi14 != null && <span className="text-mute">RSI <span className="num text-dim">{fmt(h.stats.rsi14, 0)}</span></span>}
          <span className="text-2xs"><span className="text-info">— SMA50</span> <span className="text-violet">— SMA200</span></span>
        </div>
      )}
      <div className="flex-1 min-h-0">
        {q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : (
          <PriceChart bars={bars} mode={mode} intraday={r.interval.endsWith("m")} sma={r.interval === "1d" || r.interval === "1wk" ? [50, 200] : []}
            overlays={overlays} showVolume={!overlays.length} />
        )}
      </div>
    </div>
  );
}
