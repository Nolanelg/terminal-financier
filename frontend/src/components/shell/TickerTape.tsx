import { useEnv } from "@/lib/hooks";
import type { MonitorRow } from "@/lib/types";
import { px } from "@/lib/format";
import { Move } from "@/components/ui/Num";
import { useTerminal } from "@/state/store";

const SHORT: Record<string, string> = {
  "^GSPC": "SPX", "^IXIC": "CCMP", "^NDX": "NDX", "^DJI": "INDU", "^RUT": "RTY", "^FCHI": "CAC", "^GDAXI": "DAX",
  "^STOXX50E": "SX5E", "^STOXX": "SXXP", "^FTSE": "UKX", "^N225": "NKY", "^HSI": "HSI", "^VIX": "VIX",
  "000001.SS": "SHCOMP", "^KS11": "KOSPI", "^BSESN": "SENSEX", "^AXJO": "AS51", "^GSPTSE": "SPTSX", "^BVSP": "IBOV",
  "^AEX": "AEX", "^IBEX": "IBEX", "FTSEMIB.MI": "FTSEMIB", "^SSMI": "SMI", URTH: "MSCI W*",
};

export function TickerTape() {
  const idx = useEnv<MonitorRow[]>("/api/market/monitor/indices", { refresh: 60_000 });
  const fx = useEnv<MonitorRow[]>("/api/market/monitor/fx", { refresh: 60_000 });
  const cm = useEnv<MonitorRow[]>("/api/market/monitor/commodities", { refresh: 60_000 });
  const cr = useEnv<MonitorRow[]>("/api/market/monitor/crypto", { refresh: 60_000 });
  const yl = useEnv<MonitorRow[]>("/api/market/monitor/us_yields", { refresh: 60_000 });
  const setLink = useTerminal((s) => s.setLink);
  const rows = [
    ...(idx.data?.data ?? []).filter((r) => r.symbol !== "URTH"),
    ...(yl.data?.data ?? []).map((r) => ({ ...r, name: r.symbol === "^TNX" ? "UST10Y" : r.symbol === "^FVX" ? "UST5Y" : r.symbol === "^TYX" ? "UST30Y" : "UST3M" })),
    ...(fx.data?.data ?? []).slice(0, 8),
    ...(cm.data?.data ?? []).slice(0, 8),
    ...(cr.data?.data ?? []),
  ].filter((r) => r.price !== null);
  if (!rows.length) {
    return <div className="h-[20px] text-2xs text-mute px-2 flex items-center">{idx.isError ? "Market data unavailable — check the backend" : "Loading market data…"}</div>;
  }
  const items = rows.map((r) => (
    <button key={r.symbol} className="flex items-center gap-1.5 px-3 border-r border-line hover:bg-head h-full" onClick={() => setLink("C", r.symbol)}
      title={`${r.name} — ${r.delay_minutes ? `delayed ${r.delay_minutes} min` : r.price_source === "history" ? "from price history, delay not stated" : "delayed / EOD"} — click to load in link group C`}>
      <span className="text-amber font-medium text-xs">{SHORT[r.symbol] ?? (r.name.length > 12 ? r.symbol.replace("=X", "").replace("=F", "") : r.name)}</span>
      <span className="num text-xs">{px(r.price)}</span>
      <Move v={r.change_pct} b={r.change_bp} className="text-xs" />
    </button>
  ));
  return (
    <div className="h-[20px] overflow-hidden border-b border-line bg-[#050506]" data-testid="ticker-tape">
      <div className="tape h-full">{items}{items}</div>
    </div>
  );
}
