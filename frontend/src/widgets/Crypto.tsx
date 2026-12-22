import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { DataTable } from "@/components/ui/DataTable";
import { Pct } from "@/components/ui/Num";
import { Spark } from "@/components/ui/Spark";
import { Seg } from "@/components/ui/Tabs";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";
import { big, fmt, px, ts } from "@/lib/format";
import { useTerminal } from "@/state/store";

interface Coin { id: string; symbol: string; name: string; rank: number; price: number; market_cap: number; volume_24h: number; chg_1h: number; chg_24h: number; chg_7d: number; chg_30d: number; chg_1y: number; circulating_supply: number; max_supply: number | null; ath: number; ath_change_pct: number; sparkline: number[] }
interface Global { total_market_cap_usd: number; total_volume_usd: number; dominance: Record<string, number>; mcap_change_24h_pct: number; active_cryptocurrencies: number }
interface Fng { t: number; value: number; label: string }

export default function Crypto(_: WidgetProps) {
  const [vs, setVs] = useState<"usd" | "eur">("usd");
  const m = useEnv<Coin[]>(`/api/crypto/markets?vs=${vs}&n=100`, { refresh: 120_000 });
  const g = useEnv<Global>("/api/crypto/global", { refresh: 300_000 });
  const f = useEnv<Fng[]>("/api/crypto/sentiment", { refresh: 3600_000 });
  const setLink = useTerminal((s) => s.setLink);
  useReportProv(m.data);
  const dom = g.data?.data.dominance ?? {};
  const fng = f.data?.data ?? [];
  const fngOpt = useMemo(() => ({
    tooltip: TOOLTIP, grid: { left: 26, right: 4, top: 6, bottom: 16 },
    xAxis: { type: "time", ...AX, axisLabel: { show: false } }, yAxis: { type: "value", min: 0, max: 100, ...AX },
    visualMap: { show: false, pieces: [{ lte: 25, color: "#ff4d4d" }, { gt: 25, lte: 45, color: "#ff8c2a" }, { gt: 45, lte: 55, color: "#a3a6ad" }, { gt: 55, lte: 75, color: "#7fd16b" }, { gt: 75, color: "#26d67b" }] },
    series: [{ type: "line", showSymbol: false, data: [...fng].reverse().map((x) => [x.t * 1000, x.value]), lineStyle: { width: 1 } }],
  }), [fng]);
  const cur = vs.toUpperCase();
  return (
    <div className="flex flex-col h-full">
      <div className="flex gap-4 px-2 py-1 border-b border-line text-xs items-center flex-wrap">
        <Seg opts={[{ id: "usd", label: "USD" }, { id: "eur", label: "EUR" }]} value={vs} onChange={setVs} />
        <span className="text-mute">Total mkt cap <span className="num text-fg">${big(g.data?.data.total_market_cap_usd)}</span> <Pct v={g.data?.data.mcap_change_24h_pct} /></span>
        <span className="text-mute">24h vol <span className="num text-fg">${big(g.data?.data.total_volume_usd)}</span></span>
        <span className="text-mute">BTC dom <span className="num text-amber">{fmt(dom.btc, 1)}%</span></span>
        <span className="text-mute">ETH dom <span className="num text-info">{fmt(dom.eth, 1)}%</span></span>
        <span className="text-mute">Stables <span className="num text-fg">{fmt((dom.usdt ?? 0) + (dom.usdc ?? 0), 1)}%</span></span>
        {fng[0] && <span className="text-mute" title="Alternative.me Fear & Greed — composite sentiment ESTIMATE, not market data">F&G <span className="num text-warn">{fng[0].value}</span> <span className="text-dim">{fng[0].label}</span> <span className="chip">estimate</span></span>}
      </div>
      <div className="flex flex-1 min-h-0">
        <div className="flex-1 overflow-auto">
          {m.isLoading ? <Loading /> : m.isError && !m.data ? <ErrorState error={m.error} /> : (
            <DataTable rows={m.data!.data} rowKey={(r) => r.id} onRow={(r) => setLink("B", `${r.symbol}-USD`)} cols={[
              { key: "rank", label: "#", render: (r) => <span className="text-mute num">{r.rank}</span> },
              { key: "name", label: "Asset", align: "l", render: (r) => <span><span className="sym">{r.symbol}</span> <span className="text-dim">{r.name}</span></span> },
              { key: "price", label: `Price ${cur}`, render: (r) => <span className="num">{px(r.price)}</span> },
              { key: "chg_1h", label: "1h", render: (r) => <Pct v={r.chg_1h} dp={1} /> },
              { key: "chg_24h", label: "24h", render: (r) => <Pct v={r.chg_24h} dp={1} /> },
              { key: "chg_7d", label: "7d", render: (r) => <Pct v={r.chg_7d} dp={1} /> },
              { key: "chg_30d", label: "30d", render: (r) => <Pct v={r.chg_30d} dp={1} /> },
              { key: "chg_1y", label: "1y", render: (r) => <Pct v={r.chg_1y} dp={0} /> },
              { key: "market_cap", label: "Mkt cap", render: (r) => <span className="num">{big(r.market_cap, 1)}</span> },
              { key: "volume_24h", label: "Vol 24h", render: (r) => <span className="num">{big(r.volume_24h, 1)}</span> },
              { key: "ath_change_pct", label: "vs ATH", render: (r) => <Pct v={r.ath_change_pct} dp={0} /> },
              { key: "circulating_supply", label: "Supply", title: "circulating / max", render: (r) => <span className="num text-dim">{big(r.circulating_supply, 1)}{r.max_supply ? ` / ${big(r.max_supply, 0)}` : ""}</span> },
              { key: "spark", label: "7d", render: (r) => <Spark data={r.sparkline} w={60} /> },
            ]} />
          )}
        </div>
        <div className="w-[200px] flex-none border-l border-line flex flex-col">
          <div className="section-title px-1">Dominance (est.)</div>
          {Object.entries(dom).slice(0, 8).map(([k, v]) => (
            <div key={k} className="flex items-center gap-1 px-1 text-xs"><span className="w-[36px] uppercase text-dim">{k}</span>
              <div className="flex-1 bg-[#15171b] h-[8px]"><div className="h-full bg-amber" style={{ width: `${Math.min(100, v)}%` }} /></div><span className="num w-[38px] text-right">{fmt(v, 1)}</span></div>
          ))}
          <div className="section-title px-1 mt-2">Fear & Greed (1y) — estimate</div>
          <div className="flex-1 min-h-[80px]"><EChart option={fngOpt as never} /></div>
          <div className="disclaimer px-1 pb-1"><a href="https://www.coingecko.com" target="_blank" rel="noreferrer" className="underline">Data provided by CoinGecko</a> (aggregated, ~2 min). Sentiment: <a href="https://alternative.me/crypto/fear-and-greed-index/" target="_blank" rel="noreferrer" className="underline">Crypto Fear &amp; Greed Index by Alternative.me</a>. No on-chain metrics in this view. {m.data && `Updated ${ts(m.data.provenance.as_of)}`}</div>
        </div>
      </div>
    </div>
  );
}
