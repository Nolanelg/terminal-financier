import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Move, Pct } from "@/components/ui/Num";
import { fmt, ts } from "@/lib/format";
import { useTerminal } from "@/state/store";

export interface Statement { kind: "fact" | "calculation" | "interpretation"; text: string }
interface Brief {
  generated_at: string;
  statements: Statement[];
  unusual: { symbol: string; name: string; group: string; change_pct: number; change_bp?: number | null; zscore: number }[];
  disclaimer: string;
  sections: Record<string, { symbol: string; name: string; change_pct: number | null; price: number | null }[]>;
}

const CHIP: Record<string, string> = { fact: "chip-fact", calculation: "chip-calc", interpretation: "chip-interp" };

/** Facts, calculations and interpretations, each with its label. */
export function Statements({ items }: { items: Statement[] }) {
  return (
    <div className="space-y-1">
      {items.map((s, i) => (
        <div key={i} className="flex gap-1.5 items-start">
          <span className={`chip ${CHIP[s.kind]} mt-[1px]`} title={s.kind}>{s.kind.slice(0, 4)}</span>
          <span className="text-fg leading-4">{s.text}</span>
        </div>
      ))}
    </div>
  );
}

export default function Briefing(_: WidgetProps) {
  const q = useEnv<Brief>("/api/briefing", { refresh: 300_000 });
  useReportProv(q.data);
  const setLink = useTerminal((s) => s.setLink);
  if (q.isLoading) return <Loading label="Building briefing" />;
  if (q.isError && !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!.data;
  const movers = Object.entries(d.sections).flatMap(([g, rs]) => rs.map((r) => ({ ...r, g })))
    .filter((r) => r.change_pct !== null && r.g !== "us_yields").sort((a, b) => Math.abs(b.change_pct!) - Math.abs(a.change_pct!)).slice(0, 8);
  return (
    <div className="p-2 text-xs space-y-2">
      <div className="flex items-baseline justify-between">
        <span className="text-amber font-semibold uppercase tracking-wider">Morning briefing</span>
        <span className="text-mute num text-2xs">{ts(d.generated_at)}</span>
      </div>
      <Statements items={d.statements} />
      <div>
        <div className="section-title">Largest moves (cross-asset)</div>
        {movers.map((m) => (
          <button key={m.symbol} className="flex w-full items-center gap-2 hover:bg-head" onClick={() => setLink("C", m.symbol)}>
            <span className="text-2xs text-mute w-[60px] uppercase text-left">{m.g.replace("_", " ")}</span>
            <span className="flex-1 text-left truncate">{m.name}</span>
            <Pct v={m.change_pct} />
          </button>
        ))}
      </div>
      <div>
        <div className="section-title">Unusual moves (|z| ≥ 2σ vs 1Y)</div>
        {d.unusual.length === 0 && <div className="text-mute">None among tracked instruments.</div>}
        {d.unusual.map((u) => (
          <div key={u.symbol} className="flex gap-2"><span className="flex-1 truncate">{u.name}</span><Move v={u.change_pct} b={u.group === "us_yields" ? u.change_bp : undefined} /><span className="num text-warn w-[48px] text-right">{fmt(u.zscore, 1)}σ</span></div>
        ))}
      </div>
      <div className="disclaimer">{d.disclaimer}</div>
    </div>
  );
}
