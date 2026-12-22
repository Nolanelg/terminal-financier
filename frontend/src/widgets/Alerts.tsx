import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { WidgetProps } from "./registry";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { ErrorState, Loading } from "@/components/ui/States";

/* eslint-disable @typescript-eslint/no-explicit-any */
interface Alert { id: number; kind: string; symbol: string | null; params: Record<string, any>; label: string | null; active: number; repeat: number; last_triggered: string | null; last_checked: string | null; created_at: string }
interface Ev { id: number; message: string; triggered_at: string; seen: number; kind: string }

const KINDS: Record<string, { label: string; param: string; unit: string; needsSymbol: boolean }> = {
  price_above: { label: "Price ≥ level", param: "level", unit: "", needsSymbol: true },
  price_below: { label: "Price ≤ level", param: "level", unit: "", needsSymbol: true },
  change_above: { label: "Daily change ≥ %", param: "pct", unit: "%", needsSymbol: true },
  change_below: { label: "Daily change ≤ %", param: "pct", unit: "%", needsSymbol: true },
  crypto_above: { label: "Crypto (CoinGecko id) ≥ $", param: "level", unit: "$", needsSymbol: false },
  crypto_below: { label: "Crypto (CoinGecko id) ≤ $", param: "level", unit: "$", needsSymbol: false },
  macro_release: { label: "New macro release", param: "series_id", unit: "", needsSymbol: false },
  earnings: { label: "Earnings within N days", param: "days", unit: "d", needsSymbol: true },
  news_keyword: { label: "News headline contains", param: "keyword", unit: "", needsSymbol: false },
};

export default function Alerts({ panel }: WidgetProps) {
  const qc = useQueryClient();
  const compact = !!panel.config?.compact;
  const alerts = useQuery({ queryKey: ["alerts"], queryFn: () => api.get<Alert[]>("/api/alerts"), refetchInterval: 30_000 });
  const events = useApi<Ev[]>("/api/alerts/events?limit=100", 20_000);
  const cat = useApi<{ series: { id: string; name: string; country: string }[] }>(compact ? null : "/api/macro/catalog");
  const [f, setF] = useState({ kind: "price_above", symbol: (panel.config?.prefill as string) ?? "", value: "", coin: "bitcoin", label: "", repeat: false });
  useEffect(() => { if (panel.config?.prefill) setF((x) => ({ ...x, symbol: panel.config!.prefill as string })); }, [panel.config?.prefill]);
  const [err, setErr] = useState("");
  const refresh = () => { qc.invalidateQueries({ queryKey: ["alerts"] }); qc.invalidateQueries({ queryKey: ["/api/alerts/events?limit=100"] }); qc.invalidateQueries({ queryKey: ["/api/alerts/events?unseen=true&limit=20"] }); };
  const create = async () => {
    const k = KINDS[f.kind];
    const raw = f.value.trim();
    const v = k.param === "series_id" || k.param === "keyword" ? raw : Number(raw);
    if (raw === "" || (typeof v === "number" && !Number.isFinite(v))) { setErr("Enter a value"); return; }
    try {
      setErr("");
      await api.post("/api/alerts", { kind: f.kind, symbol: k.needsSymbol ? f.symbol.toUpperCase() : f.kind.startsWith("crypto") ? f.coin : null,
        params: { [k.param]: v, ...(f.kind.startsWith("crypto") ? { coin: f.coin } : {}) }, label: f.label || null, repeat: f.repeat });
      setF({ ...f, value: "", label: "" });
      refresh();
    } catch (e) { setErr((e as Error).message); }
  };
  if (alerts.isLoading) return <Loading />;
  if (alerts.isError) return <ErrorState error={alerts.error} />;
  const k = KINDS[f.kind];
  const list = alerts.data ?? [];
  return (
    <div className="flex flex-col h-full text-xs">
      {!compact && (
        <div className="toolbar">
          <select className="inp" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value, value: "" })}>{Object.entries(KINDS).map(([id, x]) => <option key={id} value={id}>{x.label}</option>)}</select>
          {k.needsSymbol && <input className="inp w-[90px]" placeholder="symbol" value={f.symbol} onChange={(e) => setF({ ...f, symbol: e.target.value })} />}
          {f.kind.startsWith("crypto") && <input className="inp w-[90px]" placeholder="coingecko id" value={f.coin} onChange={(e) => setF({ ...f, coin: e.target.value })} />}
          {f.kind === "macro_release" ? (
            <select className="inp max-w-[200px]" value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })}><option value="">series…</option>{(cat.data?.series ?? []).filter((s) => !s.id.includes("imf_")).map((s) => <option key={s.id} value={s.id}>{s.country} · {s.name}</option>)}</select>
          ) : <input className="inp w-[90px]" placeholder={k.param} value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} />}
          <span className="text-mute">{k.unit}</span>
          <input className="inp w-[90px]" placeholder="label (opt.)" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} />
          <label className="text-2xs text-dim flex items-center gap-1" title="Re-arm after the condition resets instead of firing once"><input type="checkbox" checked={f.repeat} onChange={(e) => setF({ ...f, repeat: e.target.checked })} />repeat</label>
          <button className="btn btn-go" onClick={create}>Create</button>
          <button className="btn" onClick={async () => { await api.post("/api/alerts/evaluate"); refresh(); }} title="Evaluate all alerts now (the engine also runs in the background)">Check now</button>
          {err && <span className="text-down text-2xs">{err}</span>}
        </div>
      )}
      <div className="flex-1 overflow-auto">
        {!compact && (
          <table className="dt">
            <thead><tr><th className="l">Rule</th><th className="l">Target</th><th className="l">Condition</th><th className="l">Status</th><th className="l">Last fired</th><th></th></tr></thead>
            <tbody>{list.map((a) => (
              <tr key={a.id}>
                <td className="l">{a.label ? <span className="text-fg">{a.label} · </span> : null}<span className="text-dim">{KINDS[a.kind]?.label ?? a.kind}</span></td>
                <td className="l sym">{a.symbol ?? a.params.series_id ?? ""}</td>
                <td className="l num">{Object.entries(a.params).filter(([key]) => key !== "coin").map(([, v]) => String(v)).join(" ")}{a.repeat ? <span className="text-mute"> ↻</span> : null}</td>
                <td className="l">{a.active ? <span className="up">ARMED</span> : <span className="text-mute">{a.last_triggered ? "FIRED" : "OFF"}</span>}</td>
                <td className="l num text-2xs text-mute">{a.last_triggered ?? "—"}</td>
                <td className="whitespace-nowrap">
                  <button className="icon-btn" onClick={async () => { await api.patch(`/api/alerts/${a.id}`, { active: !a.active }); refresh(); }} title={a.active ? "Disable" : "Re-arm"}>{a.active ? "❚❚" : "▶"}</button>
                  <button className="icon-btn" onClick={async () => { await api.del(`/api/alerts/${a.id}`); refresh(); }} title="Delete">✕</button></td>
              </tr>
            ))}</tbody>
          </table>
        )}
        {!compact && list.length === 0 && <div className="empty">No alert yet. Examples: AAPL price ≥ 400 · ^GSPC daily change ≤ −2% · US.cpi_yoy new release · "ECB" news keyword.</div>}
        <div className="section-title px-1 mt-1">Triggered ({(events.data ?? []).length})</div>
        {(events.data ?? []).length === 0 && <div className="empty">Nothing triggered yet. The engine evaluates every minute.</div>}
        {(events.data ?? []).map((e) => (
          <div key={e.id} className={`px-2 py-[2px] border-b border-[#14161a] ${e.seen ? "text-dim" : "text-fg"}`}>
            <span className="num text-2xs text-warn mr-2">{e.triggered_at.slice(5, 16)}</span>{e.message}
          </div>
        ))}
      </div>
    </div>
  );
}
