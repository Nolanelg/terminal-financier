import { useMemo, useState } from "react";
import { useQueries } from "@tanstack/react-query";
import type { WidgetProps } from "./registry";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { usePanel } from "@/components/shell/Panel";
import { useEffect } from "react";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";
import { Seg } from "@/components/ui/Tabs";
import { useTerminal } from "@/state/store";
import { fmt, ts } from "@/lib/format";
import type { Point } from "@/lib/types";

interface Meta { id: string; indicator: string; country: string; country_name: string; name: string; category: string; unit: string; frequency: string; source: string; definition: string }
interface SeriesData extends Meta { points: Point[]; projection_from: string | null; stale: boolean; latest: Point | null }

export default function MacroChart({ panel }: WidgetProps) {
  const ids = (panel.config?.series as string[]) ?? ["US.cpi_yoy"];
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const [start, setStart] = useState("2015");
  const [view, setView] = useState<"chart" | "table">("chart");
  const cat = useApi<{ series: Meta[]; countries: Record<string, string> }>("/api/macro/catalog");
  const qs = useQueries({ queries: ids.map((id) => ({ queryKey: ["macro", id], queryFn: () => api.env<SeriesData>(`/api/macro/series/${id}`), staleTime: 3600_000 })) });
  const { setProv } = usePanel();
  const first = qs.find((q) => q.data)?.data;
  useEffect(() => setProv(first?.provenance, qs.flatMap((q) => (q.error ? [String((q.error as Error).message)] : []))), [first, qs.length, setProv]); // eslint-disable-line
  const loaded = qs.map((q) => q.data?.data).filter(Boolean) as SeriesData[];
  const units = [...new Set(loaded.map((s) => s.unit))];
  const option = useMemo(() => ({
    tooltip: TOOLTIP, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 }, type: "scroll" },
    grid: { left: 44, right: units.length > 1 ? 44 : 10, top: 24, bottom: 22 },
    xAxis: { type: "time", ...AX },
    yAxis: (units.length ? units.slice(0, 2) : [""]).map((u, i) => ({ type: "value", scale: true, name: u, nameTextStyle: { color: "#6b707a", fontSize: 9 }, ...AX, splitLine: i ? { show: false } : AX.splitLine })),
    series: loaded.map((s) => ({
      name: `${s.country} ${s.name}`, type: "line", showSymbol: false, yAxisIndex: Math.max(0, Math.min(1, units.indexOf(s.unit))),
      step: s.frequency === "D" && s.indicator.includes("policy") ? "end" : undefined, lineStyle: { width: 1.3 },
      data: s.points.filter((p) => p.date >= start).map((p) => [p.date, p.value]),
      markArea: s.projection_from ? { silent: true, itemStyle: { color: "rgba(180,140,255,.07)" }, data: [[{ xAxis: s.projection_from, name: "IMF projection" }, { xAxis: "2035-01-01" }]] } : undefined,
    })),
  }), [loaded, start, units]);
  const options = cat.data?.series ?? [];
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <select className="inp max-w-[260px]" value="" onChange={(e) => e.target.value && setCfg(panel.i, { series: [...ids.filter((x) => x !== e.target.value), e.target.value].slice(-6) })} aria-label="Add series">
          <option value="">+ add series…</option>
          {Object.entries(cat.data?.countries ?? {}).map(([c, cn]) => (
            <optgroup key={c} label={cn}>{options.filter((o) => o.country === c).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</optgroup>
          ))}
        </select>
        <Seg opts={["2000", "2010", "2015", "2020", "2023"]} value={start as never} onChange={setStart} />
        <Seg opts={[{ id: "chart", label: "Chart" }, { id: "table", label: "Table" }]} value={view} onChange={setView} />
        {ids.map((id) => <button key={id} className="chip hover:text-down" onClick={() => setCfg(panel.i, { series: ids.filter((x) => x !== id) })}>{id} ✕</button>)}
      </div>
      {units.length > 2 && <div className="text-2xs text-warn px-1">⚠ {units.length} different units — only two axes drawn; read the legend carefully.</div>}
      <div className="flex-1 min-h-0 overflow-auto">
        {view === "chart" ? <EChart option={option as never} /> : (
          <table className="dt">
            <thead><tr><th className="l">Date</th>{loaded.map((s) => <th key={s.id} title={s.definition}>{s.id}</th>)}</tr></thead>
            <tbody>{[...new Set(loaded.flatMap((s) => s.points.filter((p) => p.date >= start).map((p) => p.date)))].sort().reverse().slice(0, 400).map((d) => (
              <tr key={d}><td className="l num">{d}</td>{loaded.map((s) => <td key={s.id} className="num">{fmt(s.points.find((p) => p.date === d)?.value, 2)}</td>)}</tr>
            ))}</tbody>
          </table>
        )}
      </div>
      <div className="px-1 text-[9.5px] text-mute border-t border-line truncate">
        {loaded.map((s) => `${s.id}: ${s.unit}, ${s.frequency}, ${s.source}, last ${s.latest?.date ?? "—"}${s.stale ? " (STALE)" : ""}`).join(" · ")}
        {first && ` · fetched ${ts(first.provenance.fetched_at)}`}
      </div>
    </div>
  );
}
