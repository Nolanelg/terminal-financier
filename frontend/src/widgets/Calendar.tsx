import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Seg } from "@/components/ui/Tabs";
import { Pct } from "@/components/ui/Num";
import { big, fmt } from "@/lib/format";
import { useTerminal } from "@/state/store";

/* eslint-disable @typescript-eslint/no-explicit-any */
interface Ev { type: "economic" | "earnings" | "central_bank" | "dividend"; time: string; title: string; country?: string; period?: string; actual?: string | null; consensus?: string | null; prior?: string | null; symbol?: string; timing?: string; eps_estimate?: number | null; eps_actual?: number | null; surprise_pct?: number | null; market_cap?: number; own?: boolean; url?: string; all_day?: boolean }

const iso = (d: Date) => d.toISOString().slice(0, 10);
const MAJOR = new Set(["US", "EZ", "EA", "EU", "DE", "FR", "GB", "UK", "JP", "CN", "IT", "ES", "CA", "CH"]);

export default function CalendarWidget({ panel }: WidgetProps) {
  const compact = !!panel.config?.compact;
  const [view, setView] = useState<"day" | "week" | "month">(compact ? "week" : "week");
  const [offset, setOffset] = useState(0);
  const [kinds, setKinds] = useState<string[]>(["economic", "earnings", "central_banks", "own"]);
  const [majorOnly, setMajorOnly] = useState(true);
  const [region, setRegion] = useState("us");
  const tz = useTerminal((s) => s.tz);
  const setLink = useTerminal((s) => s.setLink);
  const { start, end } = useMemo(() => {
    const now = new Date();
    const d = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
    if (view === "day") { d.setUTCDate(d.getUTCDate() + offset); return { start: iso(d), end: iso(d) }; }
    if (view === "week") { const dow = (d.getUTCDay() + 6) % 7; d.setUTCDate(d.getUTCDate() - dow + offset * 7); const e = new Date(d); e.setUTCDate(e.getUTCDate() + 6); return { start: iso(d), end: iso(e) }; }
    const m = new Date(Date.UTC(now.getFullYear(), now.getMonth() + offset, 1)); const e = new Date(Date.UTC(m.getUTCFullYear(), m.getUTCMonth() + 1, 0));
    return { start: iso(m), end: iso(e) };
  }, [view, offset]);
  const q = useEnv<{ events: Ev[] }>(`/api/calendar?start=${start}&end=${end}&kinds=${kinds.join(",")}&region=${region}`, { refresh: 600_000 });
  useReportProv(q.data);
  const events = (q.data?.data.events ?? []).filter((e) => e.type !== "economic" || !majorOnly || MAJOR.has(e.country ?? ""))
    .filter((e) => e.type !== "earnings" || e.own || !compact || (e.market_cap ?? 0) > 50e9);
  const byDay = new Map<string, Ev[]>();
  for (const e of events) {
    const k = e.all_day ? e.time.slice(0, 10) : new Date(e.time).toLocaleDateString("en-CA", { timeZone: tz });
    byDay.set(k, [...(byDay.get(k) ?? []), e]);
  }
  const fmtTime = (e: Ev) => e.all_day ? "all day" : new Date(e.time).toLocaleTimeString("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit" });
  const toggle = (k: string) => setKinds((x) => x.includes(k) ? x.filter((y) => y !== k) : [...x, k]);
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <Seg opts={["day", "week", "month"] as const} value={view} onChange={(v) => { setView(v); setOffset(0); }} />
        <button className="btn" onClick={() => setOffset((o) => o - 1)}>◀</button><button className="btn" onClick={() => setOffset(0)}>Now</button><button className="btn" onClick={() => setOffset((o) => o + 1)}>▶</button>
        <span className="num text-2xs text-dim">{start} → {end}</span>
        {!compact && (<>
          {[["economic", "Macro"], ["earnings", "Earnings"], ["central_banks", "CB"], ["own", "My names"]].map(([k, l]) => <button key={k} className={`btn ${kinds.includes(k) ? "on" : ""}`} onClick={() => toggle(k)}>{l}</button>)}
          <label className="text-2xs text-dim flex items-center gap-1"><input type="checkbox" checked={majorOnly} onChange={(e) => setMajorOnly(e.target.checked)} />major economies</label>
          <select className="inp" value={region} onChange={(e) => setRegion(e.target.value)} title="Earnings region">{["us", "fr", "de", "gb", "jp", "nl", "ch", "it", "es"].map((r) => <option key={r}>{r}</option>)}</select>
        </>)}
        <span className="text-2xs text-mute ml-auto">TZ {tz}</span>
      </div>
      <div className="flex-1 overflow-auto">
        {q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : (
          <table className={compact ? "dt [&_td]:!px-1 [&_th]:!px-1" : "dt"}>
            <thead><tr><th className="l">Time</th><th className="l">Ctry</th><th className="l">Event</th>{!compact && <th className="l">Period</th>}<th>Actual</th><th title="Consensus">{compact ? "Cons." : "Consensus"}</th><th title="Company results only: earnings per share reported against expected, in % (Yahoo). Green = above, red = below. Blank when it does not match the two figures, or when the expected earnings are negative or below 0.10">Surprise</th><th>Prior</th></tr></thead>
            <tbody>{[...byDay.entries()].map(([day, evs]) => [
              <tr key={day}><td className="group" colSpan={compact ? 7 : 8}>{new Date(day + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "long", day: "2-digit", month: "short", year: "numeric" })} · {evs.length} events</td></tr>,
              ...evs.map((e, i) => { const period = e.period ?? (e.market_cap ? `cap ${big(e.market_cap, 0)}` : ""); return (
                <tr key={day + i} className={e.type === "earnings" || e.type === "dividend" ? "clickable" : ""} onClick={() => e.symbol && setLink("A", e.symbol)}>
                  <td className="l num text-dim">{fmtTime(e)}</td>
                  <td className="l text-2xs">{e.type === "economic" || e.type === "central_bank" ? <span className="text-info">{e.country}</span> : <span className="sym">{e.symbol}</span>}</td>
                  <td className={compact ? "l truncate w-full max-w-0 min-w-[80px]" : "l"} title={compact ? [e.title, period, e.timing].filter(Boolean).join(" · ") : undefined}>
                    {e.type === "central_bank" && <span className="chip text-amber border-amber/50 mr-1">CB</span>}
                    {e.type === "earnings" && <span className="chip text-violet mr-1">ERN</span>}
                    {e.type === "dividend" && <span className="chip text-up mr-1">DIV</span>}
                    {e.own && <span className="chip text-warn mr-1" title="In your watchlist or portfolio">MINE</span>}
                    {e.url ? <a className="hover:underline" href={e.url} target="_blank" rel="noreferrer">{e.title}</a> : e.title}
                    {e.timing && <span className="text-mute text-2xs ml-1">{e.timing}</span>}
                  </td>
                  {!compact && <td className="l text-dim">{period}</td>}
                  <td className="num text-fg">{e.type === "earnings" ? fmt(e.eps_actual) : e.actual ?? ""}</td>
                  <td className="num text-amber">{e.type === "earnings" ? fmt(e.eps_estimate) : e.consensus ?? ""}</td>
                  <td>{e.type === "earnings" && e.surprise_pct != null && <Pct v={Number(e.surprise_pct.toFixed(1)) || 0} dp={1} />}</td>
                  <td className="num text-dim">{e.prior ?? ""}</td>
                </tr>
              ); }),
            ])}</tbody>
          </table>
        )}
        {q.data && events.length === 0 && <div className="empty">No event in this range for the selected filters.</div>}
      </div>
      <div className="disclaimer px-1 border-t border-line">Yahoo currently gives no consensus for economic releases: left blank, never estimated here. Surprise: company results only, left out when unreliable. Earnings dates may be provisional.</div>
    </div>
  );
}
