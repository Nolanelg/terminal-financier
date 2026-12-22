import { useMemo } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";
import { bp, fmt } from "@/lib/format";
import type { Point } from "@/lib/types";

interface Row { country: string; name: string; date: string; yield: number; chg_1y_bp: number | null; spread_vs_de_bp: number | null; history: Point[] }

export default function Sovereigns(_: WidgetProps) {
  const q = useEnv<Row[]>("/api/rates/sovereigns", { refresh: 6 * 3600_000 });
  useReportProv(q.data);
  const rows = q.data?.data ?? [];
  const option = useMemo(() => ({
    tooltip: TOOLTIP, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } }, grid: { left: 30, right: 8, top: 22, bottom: 20 },
    xAxis: { type: "time", ...AX }, yAxis: { type: "value", ...AX },
    series: rows.map((r) => ({ name: r.country, type: "line", showSymbol: false, lineStyle: { width: 1 }, data: r.history.map((p) => [p.date, p.value]) })),
  }), [rows]);
  if (q.isLoading) return <Loading />;
  if (q.isError && !q.data) return <ErrorState error={q.error} />;
  return (
    <div className="flex flex-col h-full">
      <table className="dt flex-none">
        <thead><tr><th className="l">10Y govt</th><th>Yield</th><th>Δ1Y</th><th>vs Bund</th><th>Month</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.country}><td className="l">{r.name}</td><td className="num text-fg">{fmt(r.yield, 2)}%</td>
            <td className={`num ${(r.chg_1y_bp ?? 0) >= 0 ? "up" : "down"}`}>{bp(r.chg_1y_bp)}</td><td className="num text-amber">{r.spread_vs_de_bp == null ? "—" : `${fmt(r.spread_vs_de_bp, 0)}bp`}</td><td className="num text-mute">{r.date.slice(0, 7)}</td></tr>
        ))}</tbody>
      </table>
      <div className="flex-1 min-h-[80px]"><EChart option={option as never} /></div>
      <div className="disclaimer px-1">Monthly averages (OECD MEI via FRED) — not intraday quotes.</div>
    </div>
  );
}
