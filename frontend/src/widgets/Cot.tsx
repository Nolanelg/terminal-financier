import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { EChart, AX, PALETTE, TOOLTIP } from "@/components/charts/EChart";
import { big, fmt, pct, signed } from "@/lib/format";

interface Extreme { date: string; net: number }
interface Row {
  id: string; market: string; category: string; contract: string; unit: string | null; date: string; late: boolean; net: number; long: number; short: number; oi: number | null;
  net_pct_oi: number | null; change_1w: number | null; change_from: string | null; rank_3y: number | null; low_3y: Extreme | null; high_3y: Extreme | null;
  history: [string, number, number | null][];
}
interface Cot { last: string; age_days: number; missing: string[]; rows: Row[] }

/** Same colour for a category whatever the market. */
const COLOUR: Record<string, string> = { "Leveraged funds": PALETTE[0], "Asset managers": PALETTE[1], "Managed money": PALETTE[3] };
const weekday = (day: string) => new Date(`${day}T00:00:00Z`).toLocaleDateString("en-US", { weekday: "long", timeZone: "UTC" });
const extreme = (x: Extreme) => `${signed(x.net, 0)} (${x.date})`;

export default function CotPanel(_: WidgetProps) {
  const q = useEnv<Cot>("/api/cot", { refresh: 1800_000 });
  useReportProv(q.data);
  const [sel, setSel] = useState<string | null>(null);
  const d = q.data?.data;
  const market = d?.rows.some((r) => r.market === sel) ? sel : d?.rows[0]?.market;
  const shown = useMemo(() => d?.rows.filter((r) => r.market === market) ?? [], [d, market]);
  const option = useMemo(() => ({
    useUTC: true, // report dates are days, not instants: the same day in every time zone
    tooltip: { ...TOOLTIP, confine: true, formatter: (ps: { seriesName: string; marker: string; value: [string, number, number | null] }[]) =>
      [ps[0].value[0], ...ps.map((p) => `${p.marker}${p.seriesName} ${signed(p.value[1], 0)} (${pct(p.value[2], 1)} of open interest)`)].join("<br/>") },
    legend: { type: "scroll", top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } }, grid: { left: 52, right: 10, top: 22, bottom: 22 },
    xAxis: { type: "time", ...AX, axisLine: { ...AX.axisLine, onZero: false } }, yAxis: { type: "value", ...AX, axisLabel: { ...AX.axisLabel, formatter: (v: number) => big(v, Math.abs(v) < 1e6 ? 0 : 1) } },
    series: shown.map((r, i) => ({ name: r.category, type: "line", showSymbol: false, color: COLOUR[r.category], lineStyle: { width: 1.3 }, data: r.history,
      ...(i === 0 && { markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: "#5c626c", type: "solid", width: 1 }, data: [{ yAxis: 0 }] } }) })),
  }), [shown]);
  if (q.isError && !d) return <ErrorState error={q.error} />;
  if (!d) return <Loading />;
  const late = d.rows.filter((r) => r.late);
  let group = "";
  return (
    <div className="flex flex-col h-full">
      <div className="px-1 py-0.5 text-xs flex-none" data-testid="cot-date">Positions as of <span className="text-amber">{weekday(d.last)} {d.last}</span>, futures only, in contracts</div>
      {(d.missing.length > 0 || late.length > 0) && (
        <div className="px-1 text-xs text-warn flex-none" role="status">
          {d.missing.length > 0 && <>Not available: {d.missing.join(", ")}. </>}{late.length > 0 && <>Older report: {late.map((r) => `${r.market}, ${r.category} (${r.date})`).join("; ")}.</>}
        </div>)}
      <div className="flex flex-1 min-h-0">
        <div className="w-[52%] flex-none overflow-auto border-r border-line">
          <table className="dt" aria-label="Net positions">
            <thead><tr><th className="l">Category</th><th title="Long minus short contracts of the category">Net</th><th title="Net position in % of all open contracts">% of OI</th>
              <th title="Change of the net position against the report closest to seven days earlier">Δ1W</th><th title="Place of the net position over the last 3 years: 0 = lowest, 100 = highest">3Y 0-100</th></tr></thead>
            <tbody>{d.rows.map((r) => {
              const head = r.market !== group ? ((group = r.market), <tr key={`g-${r.market}`}><td className="group" colSpan={5}>{r.market}</td></tr>) : null;
              return [head, (
                <tr key={r.id} className={`clickable ${r.market === market ? "sel" : ""}`} onClick={() => setSel(r.market)}>
                  <td className="l"><span aria-hidden className="inline-block w-2 h-2 mr-1" style={{ background: COLOUR[r.category] }} />{r.category}</td>
                  <td className="num text-fg" title={`Long ${fmt(r.long, 0)}, short ${fmt(r.short, 0)}`}>{signed(r.net, 0)}</td>
                  <td className="num" title={`Open interest: ${fmt(r.oi, 0)}`}>{pct(r.net_pct_oi, 1)}</td>
                  <td className="num" title={r.change_from ? `Since the report of ${r.change_from}` : "No report about a week earlier"}>{signed(r.change_1w, 0)}</td>
                  <td className="num" title={r.low_3y && r.high_3y ? `Lowest ${extreme(r.low_3y)}, highest ${extreme(r.high_3y)}` : "Less than three years of comparable reports"}>{fmt(r.rank_3y, 0)}</td>
                </tr>)];
            })}</tbody>
          </table>
          <div className="disclaimer p-1" data-testid="cot-note">
            3Y 0-100: 0 is the lowest net position of the last three years, 100 the highest. Monday&apos;s positions are generally published on Wednesday, and Wednesday&apos;s on Friday, at 3:30 pm in New York; US holidays move these dates. Until mid-December 2026 there was one report a week: Tuesday&apos;s positions, published on Friday.
            The categories come from the CFTC and are never added together. A short position is often one side of a hedge or an arbitrage: this is not a buy or sell signal. Source: CFTC Commitments of Traders.
          </div>
        </div>
        <div className="flex-1 min-w-0 flex flex-col">
          <div className="section-title px-1" data-testid="cot-chart-title">{market}: net position over 3 years (contracts)</div>
          <div className="flex-1 min-h-0"><EChart option={option as never} /></div>
          <div className="text-2xs text-mute px-1">{shown[0]?.contract} {shown[0]?.unit}</div>
        </div>
      </div>
    </div>
  );
}
