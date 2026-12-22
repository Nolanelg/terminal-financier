import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { usePanelSymbol, useTerminal } from "@/state/store";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Tabs } from "@/components/ui/Tabs";
import { Pct } from "@/components/ui/Num";
import { PriceHistoryNote } from "@/components/ui/SourceBadge";
import { big, fmt, pct, px, ts, NA } from "@/lib/format";
import { enc } from "@/lib/api";
import type { ReactNode } from "react";
import { LineSources } from "./LineSources";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Profile = any;

function KV({ rows }: { rows: [string, ReactNode][] }) {
  return <div className="kv">{rows.map(([k, v]) => [<div key={k + "k"}>{k}</div>, <div key={k + "v"}>{v ?? NA}</div>])}</div>;
}

type Tab = "overview" | "ratios" | "holders" | "analysts" | "insights";

export default function Security({ panel }: WidgetProps) {
  const [symbol] = usePanelSymbol(panel);
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const tab = ((panel.config?.tab as Tab) ?? "overview");
  const q = useEnv<Profile>(`/api/equity/${enc(symbol)}/profile`, { refresh: 120_000 });
  const ins = useEnv<any>(tab === "insights" ? `/api/equity/${enc(symbol)}/insights` : null);
  useReportProv(q.data);
  if (q.isLoading) return <Loading />;
  if (q.isError && !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!.data;
  const cur = d.currency ?? "";
  const fcur = d.financial_currency ?? cur;
  const la = d.latest_annual ?? {};
  const fy = d.partial;  // no trailing 12-month figures: use the last fiscal year and say so
  const f = fy ? { revenue: la.revenue, ebitda: la.ebitda, net_income: la.net_income, free_cash_flow: la.fcf, eps_ttm: la.eps_diluted, revenue_growth_yoy: la.revenue_growth, operating_margin: la.operating_margin, net_margin: la.net_margin, roe: la.roe, debt_to_equity: la.debt_to_equity } as Profile : d.fundamentals_ttm;
  const refusedTab = <div className="text-mute">Unavailable: Yahoo refuses company profiles.</div>;
  return (
    <div className="flex flex-col h-full">
      <div className="px-2 py-1 border-b border-line">
        <div className="flex items-baseline gap-2">
          <span className="sym font-semibold text-sm">{d.symbol}</span>
          <span className="text-fg truncate">{d.name}</span>
        </div>
        <div className="flex items-baseline gap-3">
          <span className="num text-xl text-fg">{px(d.price)}</span>
          <span className="text-mute text-xs">{cur}</span>
          <Pct v={d.change_pct} />
          <span className="text-2xs text-mute">{d.exchange} · {ts(d.market_time)} {d.delay_minutes ? `· delayed ${d.delay_minutes}m` : ""} · {d.market_state}</span>
        </div>
        {d.partial && <div role="status" className="text-2xs text-warn">Partial page (Yahoo refuses company profiles). Unavailable: {d.unavailable.join(", ")}.</div>}
        <div className="text-2xs text-dim">{[d.sector, d.industry, d.country].filter(Boolean).join(" · ") || d.type}</div>
      </div>
      <Tabs<Tab> tabs={[{ id: "overview", label: "DES" }, { id: "ratios", label: "Ratios" }, { id: "holders", label: "HDS" }, { id: "analysts", label: "ANR" }, { id: "insights", label: "Signals" }]}
        value={tab} onChange={(t) => setCfg(panel.i, { tab: t })} />
      <div className="flex-1 overflow-auto p-2 space-y-2 text-xs">
        {tab === "overview" && (
          <>
            <div className="grid grid-cols-2 gap-x-4">
              <KV rows={[
                ["Market cap", big(d.stats.market_cap)], ["Enterprise value", big(d.stats.enterprise_value)],
                ["Shares out", big(d.stats.shares_outstanding)], ["Float", big(d.stats.float_shares)],
                ["Beta", fmt(d.stats.beta)], ["Avg volume", big(d.stats.avg_volume, 1)],
              ]} />
              <KV rows={[
                ["52w high", px(d.stats.high_52w)], ["52w low", px(d.stats.low_52w)],
                ["SMA 50", px(d.stats.sma50)], ["SMA 200", px(d.stats.sma200)],
                ["Div. yield", pct(d.dividends.yield, 2, false)], ["Ex-div date", d.dividends.ex_date ?? NA],
              ]} />
            </div>
            {d.stats.shares_note && <div className="text-2xs text-warn">Market cap and ratios not computed — {d.stats.shares_note}.</div>}
            <div className="section-title">Valuation ({cur}){fy && d.valuation.basis ? ` — on FY ${d.valuation.basis} statements` : ""}</div>
            <div className="grid grid-cols-2 gap-x-4">
              <KV rows={[fy ? ["P/E (FY)", fmt(d.valuation.pe_fy, 1)] : ["P/E (TTM)", fmt(d.valuation.pe_ttm, 1)], ["P/E (forward)", fmt(d.valuation.pe_forward, 1)], ["PEG", fmt(d.valuation.peg)], ["P/Book", fmt(d.valuation.price_to_book)]]} />
              <KV rows={[["EV/EBITDA", fmt(d.valuation.ev_to_ebitda, 1)], ["EV/Revenue", fmt(d.valuation.ev_to_revenue)], ["P/Sales", fmt(d.valuation.price_to_sales)], ["FCF yield", pct(d.valuation.fcf_yield, 2, false)]]} />
            </div>
            <div className="section-title">Fundamentals {fy ? `FY ${la.period ?? NA}` : "TTM"} ({fcur})</div>
            <div className="grid grid-cols-2 gap-x-4">
              <KV rows={[["Revenue", big(f.revenue)], ["EBITDA", big(f.ebitda)], ["Net income", big(f.net_income)], ["Free cash flow", big(f.free_cash_flow)], [fy ? "EPS diluted" : "EPS TTM", fmt(f.eps_ttm)], ["EPS fwd", fmt(f.eps_forward)]]} />
              <KV rows={[["Rev. growth y/y", pct(f.revenue_growth_yoy)], ["Op. margin", pct(f.operating_margin, 1, false)], ["Net margin", pct(f.net_margin, 1, false)], ["ROE", pct(f.roe, 1, false)], ["ROIC (FY)", pct(d.latest_annual?.roic, 1, false)], ["Debt/Equity", fmt(f.debt_to_equity)]]} />
            </div>
            <LineSources src={la.line_sources} />
            {d.description && (<><div className="section-title">Business description</div><p className="text-dim leading-4 text-[11.5px]">{d.description}</p></>)}
            <div className="text-2xs text-mute">{[d.city, d.country].filter(Boolean).join(", ")} {d.employees ? `· ${d.employees.toLocaleString()} employees` : ""} {d.website && <a className="text-cyan" href={d.website} target="_blank" rel="noreferrer">{d.website}</a>}</div>
            {d.officers?.length > 0 && (<><div className="section-title">Management</div>{d.officers.slice(0, 5).map((o: any) => <div key={o.name} className="flex gap-2"><span className="flex-1 truncate">{o.name}</span><span className="text-dim truncate max-w-[55%]">{o.title}</span></div>)}</>)}
          </>
        )}
        {tab === "ratios" && (
          <>
            <div className="section-title">Latest fiscal year {d.latest_annual?.period ?? ""} — computed by the terminal</div>
            <KV rows={[
              ["Revenue", big(d.latest_annual?.revenue)], ["EBITDA", big(d.latest_annual?.ebitda)], ["EBIT", big(d.latest_annual?.ebit)], ["Net income", big(d.latest_annual?.net_income)], ["Free cash flow", big(d.latest_annual?.fcf)],
              ["Gross margin", pct(d.latest_annual?.gross_margin, 1, false)], ["EBITDA margin", pct(d.latest_annual?.ebitda_margin, 1, false)], ["Operating margin", pct(d.latest_annual?.operating_margin, 1, false)], ["Net margin", pct(d.latest_annual?.net_margin, 1, false)],
              ["ROE", pct(d.latest_annual?.roe, 1, false)], ["ROIC", pct(d.latest_annual?.roic, 1, false)], ["Debt / equity", fmt(d.latest_annual?.debt_to_equity)], ["Net debt / EBITDA", fmt(d.latest_annual?.net_debt_to_ebitda)],
              ["Revenue growth", pct(d.latest_annual?.revenue_growth)], ["EPS growth", pct(d.latest_annual?.eps_growth)], [`Revenue CAGR (${d.latest_annual?.revenue_cagr_years ?? "?"}y)`, pct(d.latest_annual?.revenue_cagr)],
              ["Payout ratio", pct(d.dividends.payout_ratio, 1, false)], ["Dividend rate", fmt(d.dividends.rate)], ["5y avg yield", pct(d.dividends.five_year_avg_yield, 2, false)],
            ]} />
            <LineSources src={la.line_sources} />
            <div className="disclaimer">ROIC = EBIT × (1 − effective tax rate) / (equity + total debt). Effective tax clamped to [0, 50%]; 21% fallback when pre-tax income ≤ 0.</div>
          </>
        )}
        {tab === "holders" && (fy ? refusedTab :
          <>
            <KV rows={[["Insiders", pct(d.ownership.insiders_pct, 2, false)], ["Institutions", pct(d.ownership.institutions_pct, 2, false)], ["# institutions", fmt(d.ownership.institutions_count, 0)]]} />
            <div className="section-title">Top institutional holders</div>
            {d.ownership.top_institutions.length === 0 && <div className="text-mute">Not available from the source for this security.</div>}
            <table className="dt"><tbody>{d.ownership.top_institutions.map((h: any) => (
              <tr key={h.holder}><td className="l truncate max-w-[180px]">{h.holder}</td><td>{pct(h.pct, 2, false)}</td><td>{big(h.shares)}</td><td className="text-mute">{h.reported}</td></tr>))}</tbody></table>
            {d.ownership.insiders.length > 0 && (<><div className="section-title">Insiders</div>
              <table className="dt"><tbody>{d.ownership.insiders.map((h: any) => (<tr key={h.name}><td className="l">{h.name}</td><td className="l text-dim">{h.relation}</td><td>{big(h.shares)}</td></tr>))}</tbody></table></>)}
          </>
        )}
        {tab === "analysts" && (fy ? refusedTab :
          <>
            <div className="text-2xs text-warn">Third-party consensus as published by Yahoo Finance's data vendors — not produced by this terminal.</div>
            <KV rows={[["Recommendation", d.analysts.recommendation?.toUpperCase() ?? NA], ["# analysts", fmt(d.analysts.count, 0)], ["Target mean", px(d.analysts.target_mean)], ["Target high / low", `${px(d.analysts.target_high)} / ${px(d.analysts.target_low)}`], ["Mean target vs price", pct(d.analysts.target_mean && d.price ? (d.analysts.target_mean / d.price - 1) * 100 : null)]]} />
            <div className="section-title">Rating distribution</div>
            <div className="flex h-[14px] w-full">{(["strongBuy", "buy", "hold", "sell", "strongSell"] as const).map((k, i) => {
              const tot = Object.values(d.analysts.distribution as Record<string, number>).reduce((a, b) => a + (b ?? 0), 0) || 1;
              const v = d.analysts.distribution[k] ?? 0;
              return <div key={k} title={`${k}: ${v}`} style={{ width: `${(v / tot) * 100}%`, background: ["#1f9d55", "#26d67b", "#6b707a", "#ff8c2a", "#ff4d4d"][i] }} className="text-[9px] text-black text-center">{v || ""}</div>;
            })}</div>
            <div className="section-title">Estimates (consensus)</div>
            <table className="dt"><thead><tr><th className="l">Period</th><th>End</th><th>EPS avg</th><th>Low</th><th>High</th><th>#</th><th>Revenue avg</th></tr></thead>
              <tbody>{d.analysts.earnings_trend.map((t: any) => (<tr key={t.period}><td className="l">{t.period}</td><td>{t.end}</td><td>{fmt(t.eps_avg)}</td><td>{fmt(t.eps_low)}</td><td>{fmt(t.eps_high)}</td><td>{fmt(t.eps_analysts, 0)}</td><td>{big(t.rev_avg)}</td></tr>))}</tbody></table>
            <div className="section-title">Earnings history</div>
            <table className="dt"><thead><tr><th className="l">Quarter</th><th>Actual</th><th>Estimate</th><th>Surprise</th></tr></thead>
              <tbody>{d.earnings.history.map((e: any) => (<tr key={e.quarter}><td className="l">{e.quarter}</td><td>{fmt(e.eps_actual)}</td><td>{fmt(e.eps_estimate)}</td><td><Pct v={e.surprise_pct} /></td></tr>))}</tbody></table>
            <div className="text-dim">Next earnings: {d.earnings.next_dates.join(" / ") || NA}</div>
          </>
        )}
        {tab === "insights" && (ins.isLoading ? <Loading /> : ins.data ? (
          <>
            {ins.data.data.statements.map((s: any, i: number) => (
              <div key={i} className="flex gap-1.5"><span className={`chip ${s.kind === "fact" ? "chip-fact" : s.kind === "calculation" ? "chip-calc" : "chip-interp"}`}>{s.kind.slice(0, 4)}</span><span>{s.text}</span></div>
            ))}
            <div className="section-title">Technical profile (computed)</div>
            <KV rows={[["RSI(14)", fmt(ins.data.data.technical.rsi14, 0)], ["Last move z-score", fmt(ins.data.data.technical.zscore, 2)], ["vs 52w high", pct(ins.data.data.technical.pct_from_52w_high)], ["vs 52w low", pct(ins.data.data.technical.pct_from_52w_low)], ["Position in 52w range", pct(ins.data.data.technical.range_position, 0, false)], ["Volatility 1Y", pct(ins.data.data.technical.vol_1y, 1, false)]]} />
            <div className="disclaimer">{ins.data.data.disclaimer}</div>
          </>
        ) : <ErrorState error={ins.error} />)}
      </div>
      <PriceHistoryNote p={q.data?.provenance} />
    </div>
  );
}
