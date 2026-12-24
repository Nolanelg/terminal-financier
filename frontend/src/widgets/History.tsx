import { useState } from "react";
import type { WidgetProps } from "./registry";
import { useApi, useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Move } from "@/components/ui/Num";
import { Seg } from "@/components/ui/Tabs";
import { dirClass, fmt, px, signed, ts } from "@/lib/format";
import { Statements, type Statement } from "./Briefing";
import { periodLabel } from "./Macro";

interface Day { day: string; state: "saved" | "missed" | "waiting"; taken_at?: string; missing?: number }
interface Overview { days: Day[]; problem: string | null; next_try: string | null }
interface Quote { symbol: string; name: string; price: number; change_pct?: number; change_bp?: number; unit?: string; market_time?: number; price_source?: string }
interface Figure { id: string; name: string; unit: string; frequency: string; source: string; polarity: number; date: string; value: number; previous: number | null; change: number | null; stale: boolean }
interface Snapshot {
  day: string; taken_at: string; missing: string[];
  headline: { tone: "up" | "down" | "mixed"; title: string; detail: string } | null;
  statements: Statement[]; key: string[]; unusual: { symbol: string; zscore: number }[]; prices: Quote[];
  macro: Record<string, Figure[]>;
  events: { type: string; time: string; all_day?: boolean; country?: string; symbol?: string; title: string; url?: string }[];
  news: { title: string; url?: string; source: string; published?: number }[];
}
type Since = Record<string, { price: number; market_time: number | null; change_pct: number | null; change_bp: number | null }>;

const COUNTRY: Record<string, string> = { US: "United States", EA: "Euro area", FR: "France" };
const DAY_CLASS = { saved: "text-fg hover:text-amber", waiting: "text-warn", missed: "text-down line-through" };

function Title({ text, url }: { text: string; url?: string }) {
  return /^https?:\/\//.test(url ?? "") ? <a className="hover:underline" href={url} target="_blank" rel="noreferrer">{text} <span className="text-cyan">↗</span></a> : <>{text}</>;
}

/** Then and now: price of the snapshot, current price and the gap (basis points for yields). */
function Prices({ label, rows, since }: { label: string; rows: (Quote & { zscore?: number })[]; since: Since }) {
  const z = rows.some((r) => r.zscore !== undefined);
  return (
    <table className="dt" aria-label={label}>
      <thead><tr><th className="l">{label}</th><th>That day</th>{z && <th title="Size of the move in standard deviations, against one year">Z</th>}<th>Snapshot</th><th>Now</th><th title="From the price of the snapshot to the current one">Since</th></tr></thead>
      <tbody>{rows.map((r) => {
        const now = since[r.symbol];
        return (
          <tr key={r.symbol}>
            <td className="l">{r.name}</td>
            <td><Move v={r.change_pct} b={r.unit === "%" ? r.change_bp ?? null : undefined} /></td>
            {z && <td className="num text-warn">{fmt(r.zscore, 1)}σ</td>}
            <td className="num" title={`Quoted ${ts(r.market_time)}${r.price_source === "history" ? " (Yahoo price history)" : ""}`}>{px(r.price)}</td>
            <td className="num text-fg" title={now ? `Quoted ${ts(now.market_time)}` : undefined}>{px(now?.price)}</td>
            <td><Move v={now?.change_pct} b={r.unit === "%" ? now?.change_bp ?? null : undefined} /></td>
          </tr>
        );
      })}</tbody>
    </table>
  );
}

function Macro({ snap }: { snap: Snapshot }) {
  return (
    <table className="dt" aria-label="Macro figures">
      <thead><tr><th className="l">Indicator</th><th>Value</th><th>Prior</th><th>Chg</th><th className="l">Period</th><th className="l">Unit</th><th className="l">Src</th></tr></thead>
      <tbody>{Object.entries(snap.macro).map(([c, rows]) => [
        <tr key={c}><td className="group" colSpan={7}>{COUNTRY[c] ?? c}{rows.length === 0 && " · not in this snapshot"}</td></tr>,
        ...rows.map((r) => (
          <tr key={r.id}>
            <td className="l">{r.name}{r.stale && <span className="text-[#ff8c2a] ml-1">STALE</span>}</td>
            <td className="num text-fg">{fmt(r.value, Math.abs(r.value) > 1000 ? 0 : 2)}</td>
            <td className="num text-dim">{fmt(r.previous, Math.abs(r.previous ?? 0) > 1000 ? 0 : 2)}</td>
            <td className={`num ${dirClass((r.change ?? 0) * r.polarity)}`}>{signed(r.change, Math.abs(r.change ?? 0) > 100 ? 0 : 2)}</td>
            <td className="l num text-2xs text-dim">{periodLabel(r.date, r.frequency)}</td>
            <td className="l text-2xs text-mute">{r.unit}</td><td className="l text-2xs text-mute">{r.source.split(" ")[0]}</td>
          </tr>
        )),
      ])}</tbody>
    </table>
  );
}

function Brief({ snap, since }: { snap: Snapshot; since: Since }) {
  const quotes = new Map(snap.prices.map((p) => [p.symbol, p]));
  const rows = (xs: { symbol: string; zscore?: number }[]) => xs.flatMap((x) => { const q = quotes.get(x.symbol); return q ? [{ ...q, ...x }] : []; });
  return (
    <div className="p-2 text-xs space-y-2">
      {snap.headline && <div><span className={`font-semibold uppercase tracking-wider mr-2 ${snap.headline.tone === "mixed" ? "text-warn" : snap.headline.tone}`}>{snap.headline.title}</span><span className="text-dim">{snap.headline.detail}</span></div>}
      <Prices label="Key figures" rows={rows(snap.key.map((symbol) => ({ symbol })))} since={since} />
      {snap.unusual.length > 0 ? <Prices label="Unusual moves" rows={rows(snap.unusual.map(({ symbol, zscore }) => ({ symbol, zscore })))} since={since} />
        : <div className="text-mute">No unusual move that day (|z| ≥ 2σ vs 1Y).</div>}
      <Statements items={snap.statements} />
      <div>
        <div className="section-title">Events to come, seen from that day</div>
        {snap.events.length === 0 && <div className="text-mute">None chosen.</div>}
        {snap.events.map((e, i) => <div key={i} className="flex gap-2"><span className="num text-dim w-[104px]">{e.all_day ? e.time.slice(0, 10) : ts(e.time)}</span><span className="num text-cyan w-[34px] truncate">{e.symbol ?? e.country}</span><span className="flex-1 truncate"><Title text={e.title} url={e.url} /></span></div>)}
      </div>
      <div>
        <div className="section-title">Headlines of that day</div>
        {snap.news.length === 0 && <div className="text-mute">None chosen.</div>}
        {snap.news.map((n, i) => <div key={i} className="flex gap-2"><span className="num text-dim w-[104px]">{ts(n.published)}</span><span className="flex-1"><Title text={n.title} url={n.url} /></span><span className="text-mute">{n.source}</span></div>)}
      </div>
    </div>
  );
}

export default function History(_: WidgetProps) {
  const q = useApi<Overview>("/api/history", 60_000);
  const [picked, setPicked] = useState<string>();
  const [view, setView] = useState<"briefing" | "macro">("briefing");
  const days = q.data?.days ?? [];
  const at = Math.max(0, days.findIndex((d) => (picked ? d.day === picked : d.state === "saved")));
  const day: Day | undefined = days[at];
  const path = day?.state === "saved" ? `/api/history/${day.day}` : null;
  const s = useApi<Snapshot>(path);
  // no placeholder: the gaps of another day must never stand next to these prices
  const since = useEnv<Since>(path && `${path}/since`, { refresh: 60_000, placeholderData: undefined });
  useReportProv(path ? since.data : null);
  if (q.isLoading) return <Loading label="Opening the history" />;
  if (q.isError && !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  if (!day) return null;
  const snap = path && s.data?.day === day.day ? s.data : undefined;
  const month = days.filter((d) => d.day.slice(0, 7) === day.day.slice(0, 7)).reverse();
  const missed = days.filter((d) => d.state === "missed").length;
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <button className="btn" title="Previous day" disabled={at >= days.length - 1} onClick={() => setPicked(days[at + 1].day)}>◀</button>
        <input type="date" className="inp" aria-label="Day" value={day.day} min={days[days.length - 1].day} max={days[0].day}
          onChange={(e) => days.some((d) => d.day === e.target.value) && setPicked(e.target.value)} />
        <button className="btn" title="Next day" disabled={at === 0} onClick={() => setPicked(days[at - 1].day)}>▶</button>
        <button className="btn" onClick={() => setPicked(undefined)}>Latest</button>
        <span className="flex-1" />
        <Seg opts={[{ id: "briefing", label: "Briefing" }, { id: "macro", label: "Macro" }]} value={view} onChange={setView} />
      </div>
      <div className="flex flex-wrap items-center gap-x-1 px-1 py-[2px] border-b border-line text-2xs">
        <span className="text-mute num mr-1">{day.day.slice(0, 7)}</span>
        {month.map((d) => (
          <button key={d.day} aria-label={`${d.day}: ${d.state}`} title={`${d.day}: ${d.state}${d.missing ? " (incomplete)" : ""}`} onClick={() => setPicked(d.day)}
            className={`num px-[3px] border ${DAY_CLASS[d.state]} ${d.day === day.day ? "border-amber" : "border-transparent"}`}>{d.day.slice(8)}</button>
        ))}
        <span className="text-mute ml-auto">{days.filter((d) => d.state === "saved").length} saved · {missed > 0 ? <span className="text-down">{missed} missed</span> : "0 missed"}</span>
      </div>
      <div className="flex-1 overflow-auto">
        {day.state === "missed" && <div className="empty">No snapshot on {day.day}. The terminal was not open that day, or Yahoo refused the quotes. A missed day stays empty: nothing is made up afterwards.</div>}
        {day.state === "waiting" && <div className="empty">{q.data?.problem ? `The snapshot of today is waiting: ${q.data.problem}. Next try at ${q.data.next_try?.slice(11, 16)}.` : "The snapshot of today is being taken. It appears here within a few minutes."}</div>}
        {path && !snap && (s.isError ? <ErrorState error={s.error} /> : <Loading label="Opening the snapshot" />)}
        {snap && <>
          <div className="px-2 pt-1 text-2xs text-dim">Snapshot taken <span className="num text-fg">{snap.taken_at.slice(0, 19).replace("T", " ")} (UTC{snap.taken_at.slice(19)})</span></div>
          {snap.missing.length > 0 && <div className="px-2 text-2xs text-warn">{snap.missing.map((m) => <div key={m}>Not in this snapshot · {m}</div>)}</div>}
          {since.isError && !since.data && <div className="px-2 text-2xs text-down">The current prices are unavailable: Yahoo does not answer.</div>}
          {view === "macro" ? <Macro snap={snap} /> : <Brief snap={snap} since={since.data?.data ?? {}} />}
        </>}
      </div>
      <div className="disclaimer px-1 border-t border-line">Saved once a day on this computer, never changed afterwards. Prices as shown that day, often delayed: point at a price for its time. Commodities are continuous futures contracts, whose changes of contract also move the price.</div>
    </div>
  );
}
