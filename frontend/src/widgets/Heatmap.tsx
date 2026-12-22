import { useMemo } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { EChart } from "@/components/charts/EChart";
import { ErrorState, Loading } from "@/components/ui/States";
import { Seg } from "@/components/ui/Tabs";
import { PriceHistoryNote } from "@/components/ui/SourceBadge";
import { useTerminal } from "@/state/store";
import { heat, pct } from "@/lib/format";
import type { MonitorRow } from "@/lib/types";

const UNIVERSES = [
  { id: "world", label: "World" }, { id: "sectors_us", label: "US Sectors" }, { id: "us_megacaps", label: "US Mega" }, { id: "cac40", label: "CAC 40" },
];
const PERIODS = ["1D", "1W", "1M", "YTD", "1Y"] as const;

export default function Heatmap({ panel }: WidgetProps) {
  const u = (panel.config?.universe as string) ?? "world";
  const period = (panel.config?.period as string) ?? "1D";
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const setLink = useTerminal((s) => s.setLink);
  const q = useEnv<MonitorRow[]>(`/api/market/heatmap/${u}`, { refresh: 120_000 });
  useReportProv(q.data);
  const hasCap = (q.data?.data ?? []).some((r) => r.market_cap != null);
  const hasPerf = u === "world" || u === "sectors_us";
  const option = useMemo(() => {
    const rows = (q.data?.data ?? []).filter((r) => r.price !== null);
    const val = (r: MonitorRow) => (period === "1D" || !hasPerf ? r.change_pct : r.perf?.[period]) ?? null;
    const cap = period === "1D" ? 2.5 : period === "1W" ? 5 : period === "1M" ? 8 : 20;
    const groups = new Map<string, MonitorRow[]>();
    for (const r of rows) {
      const g = u === "world" ? String(r.region ?? "Other") : "";
      groups.set(g, [...(groups.get(g) ?? []), r]);
    }
    const leaf = (r: MonitorRow) => ({
      name: r.name, symbol: r.symbol, value: u === "us_megacaps" || u === "cac40" ? (r.market_cap as number) ?? 1 : 1,
      chg: val(r), itemStyle: { color: heat(val(r), cap), borderColor: "#000", borderWidth: 1 },
    });
    const data = u === "world"
      ? [...groups.entries()].map(([g, rs]) => ({ name: g, children: rs.map(leaf) }))
      : rows.map(leaf);
    return {
      tooltip: { backgroundColor: "#0d0f12", borderColor: "#33373f", textStyle: { color: "#e8e6e3", fontSize: 11 },
        formatter: (p: { data: { name: string; symbol?: string; chg?: number } }) => p.data.symbol ? `${p.data.name} (${p.data.symbol})<br/>${period}: ${pct(p.data.chg)}` : p.data.name },
      series: [{
        type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false }, width: "100%", height: "100%",
        upperLabel: { show: u === "world", height: 14, color: "#ff9e1b", fontSize: 10, backgroundColor: "#0a0b0d", formatter: (p: { name: string }) => p.name.toUpperCase() },
        label: { show: true, formatter: (p: { data: { name: string; chg?: number; symbol?: string } }) => p.data.symbol ? `{n|${p.data.name}}\n{v|${pct(p.data.chg)}}` : p.data.name,
          rich: { n: { color: "#fff", fontSize: 11, fontFamily: "IBM Plex Sans Condensed" }, v: { color: "#fff", fontSize: 11, fontFamily: "IBM Plex Mono", fontWeight: 600 } } },
        levels: u === "world" ? [{ itemStyle: { borderColor: "#000", borderWidth: 2, gapWidth: 2 } }, { itemStyle: { gapWidth: 1 } }] : [{ itemStyle: { gapWidth: 1 } }],
        data,
      }],
    };
  }, [q.data, period, u, hasPerf]);
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <Seg opts={UNIVERSES} value={u as never} onChange={(v) => setCfg(panel.i, { universe: v })} />
        {hasPerf && <Seg opts={[...PERIODS]} value={period as never} onChange={(v) => setCfg(panel.i, { period: v })} />}
        {!hasPerf && <span className="text-2xs text-mute">{hasCap ? "size = market cap" : "equal sizes (market caps unavailable)"} · colour = 1D %</span>}
      </div>
      <div className="flex-1 min-h-0">
        {q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : (
          <EChart option={option as never} onClick={(p) => { const s = (p.data as { symbol?: string })?.symbol; if (s) setLink("C", s); }} />
        )}
      </div>
      <PriceHistoryNote p={q.data?.provenance} />
    </div>
  );
}
