import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { heat, px, pct } from "@/lib/format";
import { useTerminal } from "@/state/store";
import { useState } from "react";
import { Seg } from "@/components/ui/Tabs";

interface Matrix { currencies: string[]; matrix: Record<string, Record<string, number>>; change_pct: Record<string, Record<string, number>> }

export default function Fx(_: WidgetProps) {
  const q = useEnv<Matrix>("/api/market/fx/matrix", { refresh: 60_000 });
  useReportProv(q.data);
  const [mode, setMode] = useState<"rate" | "chg">("rate");
  const setLink = useTerminal((s) => s.setLink);
  if (q.isLoading) return <Loading />;
  if (q.isError && !q.data) return <ErrorState error={q.error} />;
  const d = q.data!.data;
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar"><Seg opts={[{ id: "rate", label: "Rates" }, { id: "chg", label: "1D %" }]} value={mode} onChange={setMode} />
        <span className="text-2xs text-mute">1 unit of row currency = x column currency · click to chart</span></div>
      <div className="flex-1 overflow-auto">
        <table className="dt">
          <thead><tr><th className="l"></th>{d.currencies.map((c) => <th key={c}>{c}</th>)}</tr></thead>
          <tbody>{d.currencies.map((a) => (
            <tr key={a}><td className="l text-amber font-semibold">{a}</td>
              {d.currencies.map((b) => a === b ? <td key={b} className="text-mute">—</td> : (
                <td key={b} className="num clickable cursor-pointer" style={mode === "chg" ? { background: heat(d.change_pct[a][b], 1) } : undefined}
                  onClick={() => setLink("D", `${a}${b}=X`)} title={`${a}/${b} — 1D ${pct(d.change_pct[a][b])}`}>
                  {mode === "rate" ? px(d.matrix[a][b]) : pct(d.change_pct[a][b])}
                </td>))}
            </tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}
