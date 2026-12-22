import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Seg } from "@/components/ui/Tabs";
import { EChart, AX, TOOLTIP, PALETTE } from "@/components/charts/EChart";
import { useTerminal } from "@/state/store";
import { bp, fmt } from "@/lib/format";

interface Curve {
  country: string; title: string; tenors: string[]; tenor_years: Record<string, number>;
  latest: { date: string; curve: Record<string, number> } | null;
  compare: Record<string, { date: string; curve: Record<string, number> }>;
  spread_label: string; history: { date: string; spread: number | null; long: number | null }[];
}

export default function YieldCurve({ panel }: WidgetProps) {
  const country = (panel.config?.country as string) ?? "US";
  const compact = !!panel.config?.compact;
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const [view, setView] = useState<"curve" | "spread">("curve");
  const q = useEnv<Curve>(`/api/rates/curve/${country}`, { refresh: 3600_000 });
  useReportProv(q.data);
  const d = q.data?.data;
  const option = useMemo(() => {
    if (!d?.latest) return {};
    if (view === "spread") {
      return {
        tooltip: TOOLTIP, grid: { left: 40, right: 12, top: 14, bottom: 22 },
        xAxis: { type: "category", data: d.history.map((h) => h.date), ...AX },
        yAxis: { type: "value", ...AX, name: "bp", nameTextStyle: { color: "#6b707a", fontSize: 10 } },
        series: [{ name: d.spread_label, type: "line", showSymbol: false, data: d.history.map((h) => h.spread), lineStyle: { width: 1.2, color: "#ff9e1b" }, areaStyle: { color: "rgba(255,158,27,.08)" },
          markLine: { silent: true, symbol: "none", data: [{ yAxis: 0 }], lineStyle: { color: "#6b707a" } } }],
      };
    }
    const sets = [{ k: "Latest", c: d.latest }, ...Object.entries(d.compare).map(([k, c]) => ({ k: `-${k}`, c }))];
    return {
      tooltip: { ...TOOLTIP, trigger: "axis" }, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } },
      grid: { left: 36, right: 12, top: 22, bottom: 22 },
      xAxis: { type: "value", ...AX, min: 0, max: 30, axisLabel: { ...AX.axisLabel, formatter: (v: number) => `${v}y` } },
      yAxis: { type: "value", scale: true, ...AX, axisLabel: { ...AX.axisLabel, formatter: "{value}%" } },
      series: sets.map((s, i) => ({
        name: `${s.k} ${s.c.date}`, type: "line", symbolSize: i === 0 ? 5 : 3, lineStyle: { width: i === 0 ? 2 : 1, type: i === 0 ? "solid" : "dashed" },
        color: i === 0 ? "#ff9e1b" : PALETTE[i % PALETTE.length],
        data: d.tenors.filter((t) => s.c.curve[t] !== undefined).map((t) => [d.tenor_years[t], s.c.curve[t], t]),
      })),
    };
  }, [d, view]);
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <Seg opts={["US", "EA", "UK"]} value={country as never} onChange={(c) => setCfg(panel.i, { country: c })} />
        <Seg opts={[{ id: "curve", label: "Curve" }, { id: "spread", label: "Slope" }]} value={view} onChange={setView} />
        <span className="text-2xs text-dim truncate">{d?.title}</span>
      </div>
      <div className="flex flex-1 min-h-0">
        <div className="flex-1 min-w-0">{q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : <EChart option={option as never} />}</div>
        {d?.latest && !compact && (
          <div className="w-[190px] flex-none overflow-auto border-l border-line">
            <table className="dt">
              <thead><tr><th className="l">Tenor</th><th>Yield</th>{Object.keys(d.compare).slice(0, 2).map((k) => <th key={k}>Δ{k}</th>)}</tr></thead>
              <tbody>{d.tenors.map((t) => (
                <tr key={t}><td className="l text-dim">{t}</td><td className="num">{fmt(d.latest!.curve[t], 3)}</td>
                  {Object.entries(d.compare).slice(0, 2).map(([k, c]) => {
                    const v = d.latest!.curve[t] != null && c.curve[t] != null ? (d.latest!.curve[t] - c.curve[t]) * 100 : null;
                    return <td key={k} className={`num ${v == null ? "" : v > 0 ? "up" : v < 0 ? "down" : ""}`}>{bp(v)}</td>;
                  })}</tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
