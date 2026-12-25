import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Seg } from "@/components/ui/Tabs";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";
import { useTerminal } from "@/state/store";
import { enc } from "@/lib/api";
import { fmt, pct, dirClass } from "@/lib/format";
import { RollingView, type Rolling } from "./CompareRolling";

interface Cmp { rolling?: Rolling; dates: number[]; series: Record<string, number[]>; stats: Record<string, { name: string; total_return: number; vol: number; max_drawdown: number; sharpe_rf0: number }>; correlation: { names: string[]; matrix: number[][] }; note: string }

export default function Compare({ panel }: WidgetProps) {
  const syms = (panel.config?.symbols as string[]) ?? ["^GSPC", "^STOXX50E", "^N225"];
  const range = (panel.config?.range as string) ?? "1y";
  const rolling = panel.config?.view === "rolling";
  const window = panel.config?.window === 90 ? 90 : 30;
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const [input, setInput] = useState("");
  const q = useEnv<Cmp>(syms.length ? `/api/market/compare?symbols=${syms.map(enc).join(",")}&range=${range}${rolling ? `&window=${window}` : ""}` : null);
  useReportProv(q.data);
  const d = q.data?.data;
  const opt = useMemo(() => d ? ({
    tooltip: TOOLTIP, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } }, grid: { left: 40, right: 10, top: 22, bottom: 22 },
    xAxis: { type: "time", ...AX }, yAxis: { type: "value", scale: true, ...AX },
    series: Object.entries(d.series).map(([s, v]) => ({ name: s, type: "line", showSymbol: false, lineStyle: { width: 1.3 }, data: v.map((x, i) => [d.dates[i] * 1000, x]) })),
  }) : {}, [d]);
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <form onSubmit={(e) => { e.preventDefault(); const s = input.trim().toUpperCase(); if (s) setCfg(panel.i, { symbols: [...syms.filter((x) => x !== s), s].slice(-8) }); setInput(""); }}>
          <input className="inp w-[90px]" placeholder="+ symbol" value={input} onChange={(e) => setInput(e.target.value)} />
        </form>
        <Seg opts={["3mo", "6mo", "ytd", "1y", "2y", "5y", "10y"]} value={range as never} onChange={(r) => setCfg(panel.i, { range: r })} />
        <Seg opts={[{ id: "perf", label: "Performance" }, { id: "rolling", label: "Rolling" }]} value={rolling ? "rolling" : "perf"} onChange={(v) => setCfg(panel.i, { view: v })} />
        {rolling && <Seg opts={[{ id: "30", label: "30 sessions" }, { id: "90", label: "90 sessions" }]} value={String(window) as "30" | "90"} onChange={(n) => setCfg(panel.i, { window: Number(n) })} />}
        {syms.map((s) => <button key={s} className="chip hover:text-down" onClick={() => setCfg(panel.i, { symbols: syms.filter((x) => x !== s) })}>{s} ✕</button>)}
      </div>
      {q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : d && rolling ? (
        d.rolling?.window === window ? <RollingView symbols={syms} dates={d.dates} r={d.rolling} /> : <Loading />
      ) : d && (
        <div className="flex flex-1 min-h-0">
          <div className="flex-1 min-w-0"><EChart option={opt as never} /></div>
          <div className="w-[300px] flex-none overflow-auto border-l border-line">
            <table className="dt"><thead><tr><th className="l">Asset</th><th>Return</th><th>Vol</th><th>MaxDD</th><th>Sharpe</th></tr></thead>
              <tbody>{Object.entries(d.stats).map(([s, x]) => (<tr key={s} title={x.name}><td className="l sym">{s}</td><td className={`num ${dirClass(x.total_return)}`}>{pct(x.total_return, 1)}</td><td className="num">{fmt(x.vol, 1)}</td><td className="num down">{fmt(x.max_drawdown, 1)}</td><td className="num">{fmt(x.sharpe_rf0)}</td></tr>))}</tbody></table>
            {d.correlation.matrix.length > 0 && (<>
              <div className="section-title px-1 mt-1">Correlation (daily log returns)</div>
              <table className="dt"><thead><tr><th></th>{d.correlation.names.map((n) => <th key={n}>{n.slice(0, 6)}</th>)}</tr></thead>
                <tbody>{d.correlation.matrix.map((row, i) => <tr key={i}><td className="l sym">{d.correlation.names[i].slice(0, 8)}</td>{row.map((c, j) => <td key={j} className="num" style={{ background: `rgba(${c >= 0 ? "38,214,123" : "255,77,77"},${Math.abs(c) * 0.35})` }}>{fmt(c, 2)}</td>)}</tr>)}</tbody></table>
            </>)}
            <div className="disclaimer p-1">{d.note}</div>
          </div>
        </div>
      )}
    </div>
  );
}
