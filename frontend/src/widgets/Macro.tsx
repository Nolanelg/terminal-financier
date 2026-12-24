import { useState } from "react";
import type { WidgetProps } from "./registry";
import { useApi, useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Seg } from "@/components/ui/Tabs";
import { Spark } from "@/components/ui/Spark";
import { useTerminal } from "@/state/store";
import { dirClass, fmt, signed } from "@/lib/format";
import type { Point } from "@/lib/types";

interface Row { id: string; name: string; category: string; source: string; unit: string; frequency: string; definition: string; polarity: -1 | 0 | 1; latest: Point | null; previous: Point | null; change: number | null; stale: boolean; age_days: number | null; points: Point[]; status: string; source_url?: string }
const COUNTRIES = ["US", "EA", "FR", "DE", "UK", "JP", "CN"];
const FREQ: Record<string, string> = { D: "Daily", W: "Weekly", M: "Monthly", Q: "Quarterly", A: "Annual" };

/** Green or red by what the change means for the economy (a rise in unemployment is red), not by its sign. */
const newsClass = (r: Row) => dirClass((r.change ?? 0) * r.polarity);

export function periodLabel(date: string, f: string) {
  if (f === "Q") return `${date.slice(0, 4)}Q${Math.floor((Number(date.slice(5, 7)) - 1) / 3) + 1}`;
  if (f === "A") return date.slice(0, 4);
  if (f === "M") return date.slice(0, 7);
  return date;
}

export default function Macro({ panel }: WidgetProps) {
  const country = (panel.config?.country as string) ?? "US";
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const q = useEnv<Row[]>(`/api/macro/dashboard/${country}`, { refresh: 6 * 3600_000 });
  const cat = useApi<{ series: { id: string; country: string }[] }>("/api/macro/catalog");
  useReportProv(q.data);
  const [freq, setFreq] = useState("ALL");
  const addChart = (id: string) => {
    const st = useTerminal.getState();
    const ws = st.workspaces.find((w) => w.id === st.activeId)!;
    const mc = ws.panels.find((p) => p.type === "macrochart");
    if (mc) st.setPanelConfig(mc.i, { series: [id] });
    else st.addPanel("macrochart", { config: { series: [id] } });
  };
  const nImf = (cat.data?.series ?? []).filter((s) => s.country === country && s.id.includes(".imf_")).length;
  let last = "";
  const rows = (q.data?.data ?? []).filter((r) => freq === "ALL" || r.frequency === freq);
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <Seg opts={COUNTRIES} value={country as never} onChange={(c) => setCfg(panel.i, { country: c })} />
        <Seg opts={["ALL", "M", "Q", "A"]} value={freq as never} onChange={setFreq} />
        <span className="text-2xs text-mute">+{nImf} IMF annual series in ECST</span>
      </div>
      <div className="flex-1 overflow-auto">
        {q.isLoading ? <Loading label="Loading indicators" /> : q.isError && !q.data ? <ErrorState error={q.error} /> : (
          <table className="dt">
            <thead><tr><th className="l">Indicator</th><th>Latest</th><th>Prior</th><th title="Green: good news for the economy. Red: bad news. Grey: neutral or unchanged.">Chg</th><th className="l">Period</th><th className="l">Unit</th><th>5Y</th><th className="l">Src</th></tr></thead>
            <tbody>{rows.map((r) => {
              const head = r.category !== last ? ((last = r.category), <tr key={"g" + r.category}><td className="group" colSpan={8}>{r.category}</td></tr>) : null;
              return [head, (
                <tr key={r.id} className="clickable" onClick={() => addChart(r.id)} title={`${r.definition}\nFrequency: ${FREQ[r.frequency]}\nSource: ${r.source}\nClick to chart`}>
                  <td className="l">{r.name}{r.stale && <span className="text-[#ff8c2a] ml-1" title={`Last observation ${r.age_days} days old — series may be discontinued at source`}>STALE</span>}{r.status === "error" && <span className="text-down ml-1">ERR</span>}</td>
                  <td className="num text-fg">{fmt(r.latest?.value, Math.abs(r.latest?.value ?? 0) > 1000 ? 0 : 2)}</td>
                  <td className="num text-dim">{fmt(r.previous?.value, Math.abs(r.previous?.value ?? 0) > 1000 ? 0 : 2)}</td>
                  <td className={`num ${newsClass(r)}`}>{signed(r.change, Math.abs(r.change ?? 0) > 100 ? 0 : 2)}</td>
                  <td className="l num text-2xs text-dim">{r.latest ? periodLabel(r.latest.date, r.frequency) : "—"} <span className="text-mute">{r.frequency}</span></td>
                  <td className="l text-2xs text-mute truncate max-w-[90px]">{r.unit}</td>
                  <td><Spark data={r.points.map((p) => p.value)} w={60} /></td>
                  <td className="l text-2xs text-mute">{r.source.split(" ")[0]}</td>
                </tr>
              )];
            })}</tbody>
          </table>
        )}
      </div>
      <div className="disclaimer px-1 border-t border-line">PMIs (S&P Global / ISM) are proprietary and not freely redistributable — sentiment surveys (EC, UMich) shown instead. Click a row to chart it.</div>
    </div>
  );
}
