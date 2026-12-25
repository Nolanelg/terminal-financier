import { useEnv } from "@/lib/hooks";
import type { Provenance } from "@/lib/types";

/** Default when no market rate can be used: always shown with the reason. */
export const RISK_FREE_DEFAULT = 0.042;
/** Currency of the statements -> government curve that the Fixed Income module already loads. */
const CURVES: Record<string, { country: string; label: string }> = {
  USD: { country: "US", label: "US Treasury 10Y" },
  EUR: { country: "EA", label: "Euro area AAA governments 10Y" },
  GBP: { country: "UK", label: "UK government 10Y" },
};
const OLD_AFTER = 14 * 86400_000; // the Bank of England publishes about a week late

interface Curve { country: string; history: { date: string; long: number | null }[] }
export interface RiskFree {
  value: number;
  market: { label: string; date: string; provenance: Provenance; old: boolean } | null;
  problem: string | null; // why the default is used
}

/** Latest 10-year government rate in the currency of the statements, or the default and the reason. */
export function useRiskFree(currency: string | null | undefined): RiskFree {
  const wanted = currency ? CURVES[currency] : undefined;
  // same request and same copy as the yield curve panel; asked again every 10 minutes in case the source was down
  const q = useEnv<Curve>(wanted ? `/api/rates/curve/${wanted.country}` : null, { refresh: 600_000 });
  const none = (problem: string): RiskFree => ({ value: RISK_FREE_DEFAULT, market: null, problem });
  if (!currency) return none("the currency of the statements is unknown");
  if (!wanted) return none(`the terminal has no 10-year government rate for ${currency}, only for ${Object.keys(CURVES).join(", ")}`);
  const env = q.data?.data.country === wanted.country ? q.data : undefined; // else still the curve of the previous currency
  if (!env && !q.isError) return none(`${wanted.label} rate still loading`);
  const last = env?.data.history.filter((h) => h.long != null).pop();
  if (!env || !last) return none(`${wanted.label} rate unavailable for now`);
  return {
    value: last.long! / 100,
    market: { label: wanted.label, date: last.date, provenance: env.provenance, old: Date.now() - Date.parse(last.date) > OLD_AFTER },
    problem: null,
  };
}

/** Beside the field (below it in a narrow panel): where the rate comes from and its date, or why it is only a default. */
export function RiskFreeNote({ rf, typed }: { rf: RiskFree; typed: boolean }) {
  const rate = `${(rf.value * 100).toFixed(2)}%`;
  if (!rf.market) {
    return typed ? <div className="flex-1 min-w-[200px] leading-tight text-mute text-2xs">Entered by hand</div>
      : <div className="flex-1 min-w-[200px] leading-tight text-warn text-2xs" data-testid="rf-default">{rate} is a default assumption, not a market rate: {rf.problem}. Enter your own.</div>;
  }
  const { label, date, provenance: p, old } = rf.market;
  return (
    <div className="flex-1 min-w-[200px] leading-tight text-mute text-2xs" data-testid="rf-source" title={p.note ?? undefined}>
      {typed && `Entered by hand. Market: ${rate}, `}{label} · <span className={old ? "text-warn" : "text-dim"}>{date}{old && " (old: nothing newer from the source)"}</span>
      {" · "}{p.source_url ? <a className="hover:underline" href={p.source_url} target="_blank" rel="noreferrer">{p.source}</a> : p.source}
    </div>
  );
}
