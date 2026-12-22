import { useMemo } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";
import { useTerminal } from "@/state/store";
import { fmt } from "@/lib/format";

interface Imf { fallback?: boolean; indicator: string; name: string; unit: string; countries: Record<string, string>; series: Record<string, { year: number; value: number; projection: boolean }[]> }
const INDICATORS: Record<string, string> = { NGDP_RPCH: "Real GDP growth", PCPIPCH: "Inflation", LUR: "Unemployment", GGXWDG_NGDP: "Gov. debt % GDP", GGXCNL_NGDP: "Gov. balance % GDP", BCA_NGDPD: "Current account % GDP" };

export default function ImfWidget({ panel }: WidgetProps) {
  const ind = (panel.config?.indicator as string) ?? "NGDP_RPCH";
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const q = useEnv<Imf>(`/api/macro/compare/${ind}`);
  useReportProv(q.data);
  const d = q.data?.data;
  const years = useMemo(() => {
    if (!d) return [];
    const y = new Date().getFullYear();
    return [y - 4, y - 3, y - 2, y - 1, y, y + 1, y + 2];
  }, [d]);
  const option = useMemo(() => d ? ({
    tooltip: TOOLTIP, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } }, grid: { left: 34, right: 8, top: 22, bottom: 20 },
    xAxis: { type: "category", data: Object.keys(d.countries), ...AX }, yAxis: { type: "value", ...AX },
    series: years.slice(-4).map((y) => ({ name: `${y}${y >= new Date().getFullYear() ? "P" : ""}`, type: "bar", data: Object.keys(d.countries).map((c) => d.series[c]?.find((p) => p.year === y)?.value ?? null),
      itemStyle: y >= new Date().getFullYear() ? { opacity: 0.55 } : undefined })),
  }) : {}, [d, years]);
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <select className="inp" value={ind} onChange={(e) => setCfg(panel.i, { indicator: e.target.value })}>{Object.entries(INDICATORS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <span className="text-2xs text-mute">{d?.unit} · {d?.fallback ? <span className="text-warn">IMF unavailable — World Bank data (no projections)</span> : "P = IMF projection"}</span>
      </div>
      {q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : d && (
        <>
          <div className="h-[48%] min-h-[100px]"><EChart option={option as never} /></div>
          <div className="flex-1 overflow-auto">
            <table className="dt">
              <thead><tr><th className="l">Country</th>{years.map((y) => <th key={y} className={y >= new Date().getFullYear() ? "!text-violet" : ""}>{y}{y >= new Date().getFullYear() ? "P" : ""}</th>)}</tr></thead>
              <tbody>{Object.entries(d.countries).map(([c, n]) => (
                <tr key={c}><td className="l">{n}</td>{years.map((y) => { const p = d.series[c]?.find((x) => x.year === y); return <td key={y} className={`num ${p?.projection ? "text-violet" : ""}`}>{fmt(p?.value, 1)}</td>; })}</tr>
              ))}</tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
