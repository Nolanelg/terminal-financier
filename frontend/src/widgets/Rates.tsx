import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";
import { bp, fmt } from "@/lib/format";
import type { Point } from "@/lib/types";

interface KeyRate { id: string; label: string; group: string; series_id: string; unit: string; date?: string; value: number | null; chg_1m_bp?: number | null; chg_1y_bp?: number | null; history?: Point[] }

export default function Rates(_: WidgetProps) {
  const q = useEnv<KeyRate[]>("/api/rates/key", { refresh: 3600_000 });
  useReportProv(q.data);
  const [sel, setSel] = useState<string[]>(["fed_upper", "ecb_dfr", "sonia"]);
  const rows = q.data?.data ?? [];
  const option = useMemo(() => {
    const ss = rows.filter((r) => sel.includes(r.id) && r.history);
    return {
      tooltip: TOOLTIP, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } }, grid: { left: 36, right: 10, top: 22, bottom: 22 },
      xAxis: { type: "time", ...AX }, yAxis: { type: "value", scale: true, ...AX },
      series: ss.map((r) => ({ name: r.label, type: "line", showSymbol: false, step: r.group === "Policy rates" ? "end" : undefined, lineStyle: { width: 1.2 }, data: r.history!.map((p) => [p.date, p.value]) })),
    };
  }, [rows, sel]);
  if (q.isLoading) return <Loading />;
  if (q.isError && !q.data) return <ErrorState error={q.error} />;
  let last = "";
  return (
    <div className="flex h-full">
      <div className="w-[56%] overflow-auto border-r border-line">
        <table className="dt">
          <thead><tr><th className="l">Rate</th><th>Last</th><th>Δ1M</th><th>Δ1Y</th><th>Date</th></tr></thead>
          <tbody>{rows.map((r) => {
            const head = r.group !== last ? ((last = r.group), <tr key={"g" + r.group}><td className="group" colSpan={5}>{r.group}</td></tr>) : null;
            return [head, (
              <tr key={r.id} className={`clickable ${sel.includes(r.id) ? "sel" : ""}`} onClick={() => setSel((s) => s.includes(r.id) ? s.filter((x) => x !== r.id) : [...s, r.id].slice(-5))} title={`FRED ${r.series_id} · unit ${r.unit}`}>
                <td className="l">{r.label}</td><td className="num text-fg">{fmt(r.value, r.unit === "pp" ? 2 : 3)}{r.unit === "pp" ? "" : "%"}</td>
                <td className={`num ${(r.chg_1m_bp ?? 0) > 0 ? "up" : (r.chg_1m_bp ?? 0) < 0 ? "down" : ""}`}>{bp(r.chg_1m_bp)}</td>
                <td className={`num ${(r.chg_1y_bp ?? 0) > 0 ? "up" : (r.chg_1y_bp ?? 0) < 0 ? "down" : ""}`}>{bp(r.chg_1y_bp)}</td>
                <td className="num text-mute text-2xs">{r.date}</td>
              </tr>
            )];
          })}</tbody>
        </table>
        <div className="disclaimer px-1">Click rows to chart (max 5). OAS = option-adjusted spread in percentage points (ICE BofA via FRED).</div>
      </div>
      <div className="flex-1 min-w-0"><EChart option={option as never} /></div>
    </div>
  );
}
