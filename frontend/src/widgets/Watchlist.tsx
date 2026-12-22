import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { WidgetProps } from "./registry";
import { api, enc } from "@/lib/api";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { Loading } from "@/components/ui/States";
import { Pct, Px } from "@/components/ui/Num";
import { PriceHistoryNote } from "@/components/ui/SourceBadge";
import { useTerminal } from "@/state/store";
import { big, ts } from "@/lib/format";

interface Q { symbol: string; name: string; price: number | null; change_pct: number | null; market_cap: number | null; currency: string; market_time: number; delay_minutes: number | null }
const DEFAULT = ["AAPL", "MSFT", "NVDA", "MC.PA", "ASML.AS", "SAP.DE", "TTE.PA", "BTC-USD", "GC=F", "EURUSD=X"];

export default function Watchlist(_: WidgetProps) {
  const qc = useQueryClient();
  const wl = useQuery({ queryKey: ["watchlist"], queryFn: async () => (await api.get<{ value: string[] | null }>("/api/settings/watchlist")).value ?? DEFAULT });
  const syms = wl.data ?? [];
  const q = useEnv<Q[]>(syms.length ? `/api/market/quotes?symbols=${syms.map(enc).join(",")}` : null, { refresh: 30_000 });
  useReportProv(q.data);
  const [input, setInput] = useState("");
  const setLink = useTerminal((s) => s.setLink);
  const save = async (list: string[]) => { await api.put("/api/settings/watchlist", { value: list }); qc.invalidateQueries({ queryKey: ["watchlist"] }); };
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <form onSubmit={(e) => { e.preventDefault(); const s = input.trim().toUpperCase(); if (s && !syms.includes(s)) save([...syms, s]); setInput(""); }}>
          <input className="inp w-[110px]" placeholder="+ add ticker" value={input} onChange={(e) => setInput(e.target.value)} aria-label="Add to watchlist" />
        </form>
        <span className="text-2xs text-mute">click = load in link A</span>
      </div>
      <div className="flex-1 overflow-auto">
        {q.isLoading || wl.isLoading ? <Loading /> : (
          <table className="dt"><thead><tr><th className="l">Ticker</th><th>Last</th><th>1D</th><th>Mkt cap</th><th>Time</th><th></th></tr></thead>
            <tbody>{syms.map((s) => { const r = q.data?.data.find((x) => x.symbol === s); return (
              <tr key={s} className="clickable" onClick={() => setLink("A", s)} title={r?.name}>
                <td className="l"><span className="sym">{s}</span></td><td><Px v={r?.price} /></td><td><Pct v={r?.change_pct} /></td><td className="num text-dim">{big(r?.market_cap, 1)}</td>
                <td className="num text-mute text-2xs">{ts(r?.market_time).slice(11)}{r?.delay_minutes ? <span className="text-warn"> d</span> : ""}</td>
                <td><button className="icon-btn" onClick={(e) => { e.stopPropagation(); save(syms.filter((x) => x !== s)); }}>✕</button></td></tr>); })}</tbody></table>
        )}
      </div>
      <PriceHistoryNote p={q.data?.provenance} />
    </div>
  );
}
