import { useMemo } from "react";
import { EChart, AX, PALETTE, TOOLTIP } from "@/components/charts/EChart";
import { fmt } from "@/lib/format";

type Line = (number | null)[];
/** Computed by the server on the sessions common to every asset; null until the window is complete. */
export interface Rolling { window: number; periods: number; returns: number; reference: string | null; vol: Record<string, Line>; corr: Record<string, Line> }

const last = (v?: Line) => v?.[v.length - 1];
/** Same colour for an asset in both charts: that of its place in the list. */
const colour = (symbols: string[], s: string) => PALETTE[Math.max(symbols.indexOf(s), 0) % PALETTE.length];

function lines(symbols: string[], dates: number[], values: Record<string, Line>, yAxis: object, unit: string) {
  return {
    useUTC: true, // dates are sessions, not instants: the same day in every time zone
    tooltip: { ...TOOLTIP, confine: true, valueFormatter: (v: unknown) => (typeof v === "number" ? fmt(v) + unit : "—") },
    legend: { type: "scroll", top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } }, grid: { left: 40, right: 10, top: 22, bottom: 22 },
    xAxis: { type: "time", min: dates[0] * 1000, max: dates[dates.length - 1] * 1000, ...AX }, yAxis: { type: "value", ...AX, ...yAxis },
    series: Object.entries(values).map(([s, v]) => ({ name: s, type: "line", showSymbol: false, color: colour(symbols, s), lineStyle: { width: 1.3 }, data: v.map((x, i) => [dates[i] * 1000, x]) })),
  };
}

export function RollingView({ symbols, dates, r }: { symbols: string[]; dates: number[]; r: Rolling }) {
  const vol = useMemo(() => lines(symbols, dates, r.vol, { min: 0 }, "%"), [symbols, dates, r]);
  const corr = useMemo(() => lines(symbols, dates, r.corr, { min: -1, max: 1, interval: 0.5 }, ""), [symbols, dates, r]);
  if (r.returns < r.window) {
    return <div className="empty" role="status">Nothing to draw: {r.returns} common daily returns over this period, {r.window} needed. Choose a longer period{r.window > 30 ? " or the 30-session window" : ""}.</div>;
  }
  const missing = r.reference === null ? `No correlation: ${symbols[0]}, the first of the list, is unavailable.`
    : Object.keys(r.corr).length === 0 ? "No correlation: add a second asset." : null;
  return (
    <div className="flex flex-1 min-h-0">
      <div className="flex-1 min-w-0 flex flex-col">
        <div className="section-title px-1">Rolling volatility, annualised (%), {r.window} sessions</div>
        <div className="flex-1 min-h-0"><EChart option={vol as never} /></div>
        {missing ? <div className="empty" role="status">{missing}</div> : (<>
          <div className="section-title px-1">Rolling correlation with {r.reference}, {r.window} sessions</div>
          <div className="flex-1 min-h-0"><EChart option={corr as never} /></div>
        </>)}
      </div>
      <div className="w-[220px] flex-none overflow-auto border-l border-line">
        <table className="dt" aria-label="Latest values"><thead><tr><th className="l">Asset</th><th>Vol %</th><th title={`Correlation with ${symbols[0]}`}>Corr</th></tr></thead>
          <tbody>{Object.keys(r.vol).map((s) => (
            <tr key={s}><td className="l sym"><span aria-hidden className="inline-block w-2 h-2 mr-1" style={{ background: colour(symbols, s) }} />{s}</td>
              <td className="num">{fmt(last(r.vol[s]), 1)}</td><td className="num">{s === r.reference ? "1st" : fmt(last(r.corr[s]))}</td></tr>))}</tbody></table>
        <div className="disclaimer p-1" data-testid="rolling-note">
          {dates.length} sessions common to all assets, last {new Date(dates[dates.length - 1] * 1000).toISOString().slice(0, 10)}. Each point uses the {r.window} daily log returns before it; nothing is drawn until the window is full. Annualised over {r.periods} days a year. Local currencies, price only. Source: Yahoo Finance daily closes.
        </div>
      </div>
    </div>
  );
}
