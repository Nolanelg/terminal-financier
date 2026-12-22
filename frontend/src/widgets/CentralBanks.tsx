import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";
import { big, bp, fmt } from "@/lib/format";
import type { Point } from "@/lib/types";

/* eslint-disable @typescript-eslint/no-explicit-any */
interface Bank { id: string; name: string; country: string; currency: string; rate_label: string; rate: Point | null; rate_lower?: Point | null; rate_status: string; decisions: { date: string; from: number; to: number; change_bp: number }[]; history: Point[]; balance_sheet?: any; next_meeting: any; links: Record<string, string>; note?: string; feeds: string[] }

export default function CentralBanks({ panel }: WidgetProps) {
  const compact = !!panel.config?.compact;
  const q = useEnv<{ banks: Bank[]; meetings: any[] }>("/api/centralbanks", { refresh: 3600_000 });
  useReportProv(q.data);
  const [sel, setSel] = useState("FED");
  const banks = q.data?.data.banks ?? [];
  const b = banks.find((x) => x.id === sel) ?? banks[0];
  const histOpt = useMemo(() => b ? ({
    tooltip: TOOLTIP, grid: { left: 34, right: 44, top: 18, bottom: 20 }, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } },
    xAxis: { type: "time", ...AX }, yAxis: [{ type: "value", ...AX, name: "%", nameTextStyle: { color: "#6b707a", fontSize: 9 } }, { type: "value", ...AX, splitLine: { show: false }, axisLabel: { ...AX.axisLabel, formatter: (v: number) => big(v, 1) } }],
    series: [
      { name: b.rate_label.split("(")[0].trim(), type: "line", step: "end", showSymbol: false, data: b.history.filter((p) => p.date >= "2006").map((p) => [p.date, p.value]), lineStyle: { width: 1.5, color: "#ff9e1b" }, color: "#ff9e1b" },
      ...(b.balance_sheet?.points ? [{ name: `Balance sheet (${b.balance_sheet.unit})`, type: "line", yAxisIndex: 1, showSymbol: false, data: b.balance_sheet.points.filter((p: Point) => p.date >= "2006").map((p: Point) => [p.date, p.value]), lineStyle: { width: 1, color: "#4ea7ff" }, color: "#4ea7ff", areaStyle: { color: "rgba(78,167,255,.07)" } }] : []),
    ],
  }) : {}, [b]);
  if (q.isLoading) return <Loading />;
  if (q.isError && !q.data) return <ErrorState error={q.error} />;
  const today = new Date().toISOString().slice(0, 10);
  return (
    <div className="flex flex-col h-full">
      <table className="dt flex-none">
        <thead><tr><th className="l">Central bank</th><th>Policy rate</th><th>As of</th><th className="l">Last move</th><th className="l">Next meeting</th></tr></thead>
        <tbody>{banks.map((x) => (
          <tr key={x.id} className={`clickable ${x.id === sel ? "sel" : ""}`} onClick={() => setSel(x.id)} title={x.rate_label + (x.note ? "\n" + x.note : "")}>
            <td className="l"><span className="text-amber num mr-1">{x.id}</span>{x.name}</td>
            <td className="num text-fg">{x.rate_lower ? `${fmt(x.rate_lower.value, 2)}–` : ""}{fmt(x.rate?.value, 2)}%{x.rate_status === "stale" && <span className="text-[#ff8c2a] ml-1 text-2xs">STALE</span>}</td>
            <td className="num text-mute text-2xs">{x.rate?.date}</td>
            <td className="l">{x.decisions[0] ? <><span className={x.decisions[0].change_bp > 0 ? "up" : "down"}>{bp(x.decisions[0].change_bp)}</span> <span className="text-mute num text-2xs">{x.decisions[0].date}</span></> : <span className="text-mute">—</span>}</td>
            <td className="l text-2xs">{x.next_meeting ? <span className="num">{x.next_meeting.start === x.next_meeting.end ? x.next_meeting.start : `${x.next_meeting.start} → ${x.next_meeting.end.slice(5)}`}{x.next_meeting.sep && <span className="text-violet"> SEP</span>}</span> : <a className="text-cyan" href={Object.values(x.links)[1] ?? Object.values(x.links)[0]} target="_blank" rel="noreferrer">official calendar ↗</a>}</td>
          </tr>
        ))}</tbody>
      </table>
      {!compact && b && (
        <div className="flex flex-1 min-h-0 border-t border-line">
          <div className="flex-1 min-w-0 flex flex-col">
            <div className="flex-1 min-h-[140px]"><EChart option={histOpt as never} /></div>
            <div className="px-2 py-1 text-2xs flex flex-wrap gap-x-3">{Object.entries(b.links).map(([k, u]) => <a key={k} className="text-cyan hover:underline" href={u} target="_blank" rel="noreferrer">{k} ↗</a>)}</div>
            {b.note && <div className="disclaimer px-2 pb-1">{b.note}</div>}
          </div>
          <div className="w-[230px] flex-none overflow-auto border-l border-line">
            <div className="section-title px-1">Rate changes ({b.id}) — effective dates</div>
            {b.decisions.length === 0 ? <div className="empty">Not derivable from a step series for this bank.</div> : (
              <table className="dt"><tbody>{b.decisions.map((d) => <tr key={d.date}><td className="l num">{d.date}</td><td className="num">{fmt(d.from, 2)} → {fmt(d.to, 2)}</td><td className={`num ${d.change_bp > 0 ? "up" : "down"}`}>{bp(d.change_bp)}</td></tr>)}</tbody></table>
            )}
            <div className="section-title px-1 mt-1">Upcoming meetings</div>
            <table className="dt"><tbody>{(q.data!.data.meetings ?? []).filter((m: any) => m.end >= today).slice(0, 12).map((m: any) => (
              <tr key={m.bank + m.start}><td className="l text-amber num">{m.bank}</td><td className="l num">{m.end}</td><td className="l text-dim text-2xs truncate max-w-[110px]" title={m.title}>{m.sep ? "SEP" : m.title.includes("press") ? "+ PC" : ""}</td></tr>
            ))}</tbody></table>
          </div>
        </div>
      )}
    </div>
  );
}
