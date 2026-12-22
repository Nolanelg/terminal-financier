import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { DataTable } from "@/components/ui/DataTable";
import { Pct, Px } from "@/components/ui/Num";
import { Spark } from "@/components/ui/Spark";
import { useTerminal } from "@/state/store";
import { fmt } from "@/lib/format";
import type { MonitorRow, Point } from "@/lib/types";

interface Spot { series_id: string; name: string; unit: string; source: string; date: string; value: number; history: Point[] }

export default function Commodities(_: WidgetProps) {
  const q = useEnv<MonitorRow[]>("/api/market/monitor/commodities", { refresh: 60_000 });
  const s = useEnv<Spot[]>("/api/market/commodities/spot", { refresh: 6 * 3600_000 });
  useReportProv(q.data);
  const setLink = useTerminal((st) => st.setLink);
  return (
    <div className="flex flex-col h-full">
      <div className="px-2 py-0.5 text-2xs text-warn border-b border-line">FUTURES — continuous front-month contracts (roll at expiry). Not spot prices. Delayed per exchange rules.</div>
      <div className="flex-1 overflow-auto">
        {q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : (
          <DataTable rows={q.data!.data} rowKey={(r) => r.symbol} onRow={(r) => setLink("D", r.symbol)} group={(r) => r.group as string} cols={[
            { key: "name", label: "Contract", align: "l", render: (r) => <span title={String(r.contract)}>{r.name}</span> },
            { key: "venue", label: "Venue", align: "l", render: (r) => <span className="text-mute">{String(r.venue)}</span> },
            { key: "unit", label: "Unit", align: "l", render: (r) => <span className="text-mute text-2xs">{String(r.unit)}</span> },
            { key: "price", label: "Last", render: (r) => <Px v={r.price} /> },
            { key: "change_pct", label: "1D", render: (r) => <Pct v={r.change_pct} /> },
            { key: "1M", label: "1M", value: (r) => r.perf?.["1M"], render: (r) => <Pct v={r.perf?.["1M"]} dp={1} /> },
            { key: "YTD", label: "YTD", value: (r) => r.perf?.YTD, render: (r) => <Pct v={r.perf?.YTD} dp={1} /> },
            { key: "1Y", label: "1Y", value: (r) => r.perf?.["1Y"], render: (r) => <Pct v={r.perf?.["1Y"]} dp={1} /> },
            { key: "spark", label: "3M", render: (r) => <Spark data={r.spark} w={56} /> },
          ]} />
        )}
        <div className="section-title px-1 mt-2">Physical spot reference (EIA via FRED, daily, published with lag)</div>
        {s.isError ? <ErrorState error={s.error} /> : (
          <table className="dt">
            <thead><tr><th className="l">Spot series</th><th className="l">Unit</th><th>Value</th><th>Date</th><th>2Y</th></tr></thead>
            <tbody>{(s.data?.data ?? []).map((r) => (
              <tr key={r.series_id} title={`FRED ${r.series_id} — ${r.source}`}><td className="l">{r.name}</td><td className="l text-mute text-2xs">{r.unit}</td><td className="num">{fmt(r.value, 2)}</td><td className="num text-mute">{r.date}</td><td><Spark data={r.history.map((p) => p.value)} w={60} /></td></tr>
            ))}</tbody>
          </table>
        )}
      </div>
    </div>
  );
}
