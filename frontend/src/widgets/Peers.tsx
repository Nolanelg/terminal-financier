import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { usePanelSymbol, useTerminal } from "@/state/store";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { DataTable } from "@/components/ui/DataTable";
import { Pct } from "@/components/ui/Num";
import { big, fmt, px } from "@/lib/format";
import { enc } from "@/lib/api";

interface Peer { symbol: string; name: string; price: number; change_pct: number; currency: string; market_cap: number; pe: number; forward_pe: number; pb: number; dividend_yield: number; is_subject: boolean }

export default function Peers({ panel }: WidgetProps) {
  const [symbol] = usePanelSymbol(panel);
  const setLink = useTerminal((s) => s.setLink);
  const q = useEnv<Peer[]>(`/api/equity/${enc(symbol)}/peers`);
  useReportProv(q.data);
  if (q.isLoading) return <Loading />;
  if (q.isError && !q.data) return <ErrorState error={q.error} />;
  const rows = q.data!.data;
  const med = (k: keyof Peer) => {
    const v = rows.filter((r) => !r.is_subject).map((r) => r[k] as number).filter((x) => typeof x === "number" && x > 0).sort((a, b) => a - b);
    return v.length ? v[Math.floor(v.length / 2)] : null;
  };
  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-auto">
        <DataTable rows={rows} rowKey={(r) => r.symbol} selected={symbol} onRow={(r) => setLink(panel.link ?? "A", r.symbol)} cols={[
          { key: "symbol", label: "Ticker", align: "l", render: (r) => <span className="sym">{r.symbol}</span> },
          { key: "name", label: "Name", align: "l", render: (r) => <span className="truncate inline-block max-w-[120px] align-bottom">{r.name}</span> },
          { key: "price", label: "Last", render: (r) => <span className="num">{px(r.price)}</span> },
          { key: "change_pct", label: "1D", render: (r) => <Pct v={r.change_pct} /> },
          { key: "market_cap", label: "Mkt cap", render: (r) => <span className="num">{big(r.market_cap, 1)}</span> },
          { key: "pe", label: "P/E", render: (r) => <span className="num">{fmt(r.pe, 1)}</span> },
          { key: "forward_pe", label: "Fwd P/E", render: (r) => <span className="num">{fmt(r.forward_pe, 1)}</span> },
          { key: "pb", label: "P/B", render: (r) => <span className="num">{fmt(r.pb, 1)}</span> },
          { key: "dividend_yield", label: "Yld", render: (r) => <span className="num">{fmt(r.dividend_yield, 2)}</span> },
        ]} />
      </div>
      <div className="px-2 py-0.5 text-2xs text-dim border-t border-line">
        Peer median — P/E <span className="num text-fg">{fmt(med("pe"), 1)}</span> · Fwd P/E <span className="num text-fg">{fmt(med("forward_pe"), 1)}</span> · P/B <span className="num text-fg">{fmt(med("pb"), 1)}</span>
        <span className="text-mute"> · peers = behavioural similarity (Yahoo), currencies may differ</span>
      </div>
    </div>
  );
}
