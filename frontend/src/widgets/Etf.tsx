import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { DataTable } from "@/components/ui/DataTable";
import { Pct } from "@/components/ui/Num";
import { EChart, PALETTE } from "@/components/charts/EChart";
import { big, fmt, pct, px, ts, NA } from "@/lib/format";
import { useTerminal } from "@/state/store";
import { enc } from "@/lib/api";
import type { MonitorRow } from "@/lib/types";

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function Etf({ panel }: WidgetProps) {
  const sel = (panel.config?.symbol as string) ?? "CSPX.L";
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const setLink = useTerminal((s) => s.setLink);
  const [cmp, setCmp] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const u = useEnv<MonitorRow[]>("/api/etf/universe", { refresh: 300_000 });
  const f = useEnv<any>(`/api/etf/${enc(sel)}`);
  const c = useEnv<any[]>(cmp.length ? `/api/etf/compare?symbols=${[sel, ...cmp].map(enc).join(",")}` : null);
  useReportProv(f.data);
  const d = f.data?.data;
  const pie = useMemo(() => d ? ({
    tooltip: { trigger: "item", backgroundColor: "#0d0f12", borderColor: "#33373f", textStyle: { color: "#e8e6e3", fontSize: 11 }, formatter: "{b}: {c}%" },
    series: [{ type: "pie", radius: ["38%", "70%"], label: { color: "#a3a6ad", fontSize: 10 }, labelLine: { length: 4, length2: 4 }, itemStyle: { borderColor: "#000", borderWidth: 1 },
      data: d.sectors.map((s: any, i: number) => ({ name: s.sector, value: +s.weight.toFixed(2), itemStyle: { color: PALETTE[i % PALETTE.length] } })) }],
  }) : {}, [d]);
  return (
    <div className="flex h-full">
      <div className="w-[48%] flex flex-col border-r border-line min-w-0">
        <div className="toolbar">
          <form onSubmit={(e) => { e.preventDefault(); if (input) { setCfg(panel.i, { symbol: input.toUpperCase() }); setInput(""); } }}>
            <input className="inp w-[140px]" placeholder="Any ETF ticker (e.g. VWCE.DE)" value={input} onChange={(e) => setInput(e.target.value)} />
          </form>
          <span className="text-2xs text-mute">Curated universe — click to open, ＋ to compare</span>
        </div>
        <div className="flex-1 overflow-auto">
          {u.isLoading ? <Loading /> : u.isError && !u.data ? <ErrorState error={u.error} /> : (
            <DataTable rows={u.data!.data} rowKey={(r) => r.symbol} selected={sel} onRow={(r) => setCfg(panel.i, { symbol: r.symbol })} group={(r) => String(r.benchmark)} cols={[
              { key: "symbol", label: "Ticker", align: "l", render: (r) => <span className="sym">{r.symbol}</span> },
              { key: "issuer", label: "Issuer", align: "l", render: (r) => <span className="text-dim">{String(r.issuer)}</span> },
              { key: "replication", label: "Repl.", align: "l", render: (r) => <span className="text-2xs text-dim">{String(r.replication).replace("Physical", "Phys")}</span> },
              { key: "distribution", label: "Dist", align: "l", render: (r) => <span className="text-2xs">{String(r.distribution).slice(0, 4)}</span> },
              { key: "price", label: "Last", render: (r) => <span className="num">{px(r.price)} <span className="text-mute text-2xs">{r.currency}</span></span> },
              { key: "change_pct", label: "1D", render: (r) => <Pct v={r.change_pct} /> },
              { key: "YTD", label: "YTD", value: (r) => r.perf?.YTD, render: (r) => <Pct v={r.perf?.YTD} dp={1} /> },
              { key: "1Y", label: "1Y", value: (r) => r.perf?.["1Y"], render: (r) => <Pct v={r.perf?.["1Y"]} dp={1} /> },
              { key: "cmp", label: "", render: (r) => <button className="icon-btn" onClick={(e) => { e.stopPropagation(); setCmp((x) => x.includes(r.symbol) || r.symbol === sel ? x : [...x, r.symbol].slice(-4)); }}>＋</button> },
            ]} />
          )}
        </div>
      </div>
      <div className="flex-1 overflow-auto p-2 text-xs min-w-0">
        {f.isLoading ? <Loading /> : f.isError && !f.data ? <ErrorState error={f.error} /> : d && (
          <div className="space-y-2">
            <div className="flex items-baseline gap-2 flex-wrap">
              <span className="sym font-semibold text-sm">{d.symbol}</span><span className="text-fg">{d.name}</span>
              <span className="num text-fg text-sm">{px(d.price)} {d.currency}</span><Pct v={d.change_pct} />
              <button className="btn" onClick={() => setLink("A", d.symbol)}>Chart (A)</button>
            </div>
            <div className="grid grid-cols-2 gap-x-6">
              <div className="kv">
                <div>Issuer / family</div><div>{d.family ?? d.reference?.issuer ?? NA}</div>
                <div>Ongoing charges (TER)</div><div className="text-amber">{pct(d.ter_pct, 2, false)}</div>
                <div>Total net assets</div><div>{big(d.total_assets)}</div>
                <div>Category</div><div>{d.category ?? NA}</div>
                <div>Legal type</div><div>{d.legal_type ?? NA}</div>
                <div>Turnover</div><div>{pct(d.turnover_pct, 1, false)}</div>
              </div>
              <div className="kv">
                <div>Benchmark *</div><div>{d.reference?.benchmark ?? NA}</div>
                <div>ISIN *</div><div>{d.reference?.isin ?? NA}</div>
                <div>Replication *</div><div>{d.reference?.replication ?? NA}</div>
                <div>Distribution *</div><div>{d.reference?.distribution ?? NA}</div>
                <div>Domicile *</div><div>{d.reference?.domicile ?? NA}</div>
                <div>Yield (TTM)</div><div>{pct(d.yield_pct, 2, false)}</div>
              </div>
            </div>
            {d.reference?.url && <div className="text-2xs text-mute">* curated from issuer documents — verify on the <a className="text-cyan" href={d.reference.url} target="_blank" rel="noreferrer">issuer page / KID ↗</a></div>}
            {!d.reference && <div className="text-2xs text-mute">Not in the curated list: ISIN, replication, distribution policy unavailable from the free feed — check the issuer KID.</div>}
            <div className="section-title">Price performance (computed, trading currency)</div>
            <div className="flex gap-3 flex-wrap">{["1M", "3M", "YTD", "1Y", "3Y", "5Y"].map((k) => <span key={k}><span className="text-mute">{k} </span><Pct v={d.price_performance?.[k]} dp={1} /></span>)}
              <span className="text-mute">Vol 1Y <span className="num text-fg">{fmt(d.volatility_1y, 1)}%</span></span><span className="text-mute">MaxDD <span className="num down">{fmt(d.max_drawdown_10y, 1)}%</span></span></div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <div className="section-title">Top holdings</div>
                {d.holdings.length === 0 ? <div className="text-mute">Not published by the source.</div> :
                  <table className="dt"><tbody>{d.holdings.map((h: any) => <tr key={h.name}><td className="l truncate max-w-[150px]">{h.name}</td><td className="sym">{h.symbol}</td><td className="num">{fmt(h.weight, 2)}%</td></tr>)}</tbody></table>}
                <div className="text-2xs text-mute">Top-10 weight: {fmt(d.holdings.reduce((s: number, h: any) => s + h.weight, 0), 1)}%</div>
              </div>
              <div>
                <div className="section-title">Sector allocation</div>
                {d.sectors.length ? <div className="h-[160px]"><EChart option={pie as never} /></div> : <div className="text-mute">Not published (bond / commodity fund?).</div>}
                {Object.keys(d.asset_allocation).length > 0 && <div className="text-2xs text-dim">{Object.entries(d.asset_allocation).filter(([, v]) => (v as number) > 0).map(([k, v]) => `${k.replace("Position", "")} ${fmt(v as number, 1)}%`).join(" · ")}</div>}
                {d.bond_stats?.duration != null && <div className="text-2xs text-dim">Duration {fmt(d.bond_stats.duration, 2)}y · Maturity {fmt(d.bond_stats.maturity, 1)}y</div>}
              </div>
            </div>
            <div className="text-2xs text-mute">Geographic breakdown & tracking difference: not available from a free machine-readable source — see issuer factsheet. Data as of {ts(f.data!.provenance.fetched_at)}.</div>
            {cmp.length > 0 && (
              <div>
                <div className="section-title">Comparison <button className="icon-btn" onClick={() => setCmp([])}>clear ✕</button></div>
                {c.isLoading ? <Loading /> : c.data && (
                  <table className="dt"><thead><tr><th className="l">ETF</th><th>TER</th><th>AUM</th><th>1Y</th><th>3Y</th><th>5Y</th><th>Vol</th><th className="l">Top sector</th></tr></thead>
                    <tbody>{c.data.data.map((x: any) => (<tr key={x.symbol}><td className="l sym">{x.symbol}</td><td>{pct(x.ter_pct, 2, false)}</td><td>{big(x.total_assets)}</td>
                      <td><Pct v={x.price_performance?.["1Y"]} dp={1} /></td><td><Pct v={x.price_performance?.["3Y"]} dp={1} /></td><td><Pct v={x.price_performance?.["5Y"]} dp={1} /></td><td>{fmt(x.volatility_1y, 1)}</td><td className="l text-dim">{x.sectors[0]?.sector ?? NA}</td></tr>))}</tbody></table>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
