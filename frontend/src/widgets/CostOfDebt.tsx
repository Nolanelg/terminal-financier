import { big, pct } from "@/lib/format";
import { paidRate } from "@/lib/valuation";

/** Default pre-tax cost of debt = risk-free rate + this. An assumption, the same for every company. */
export const DEBT_SPREAD = 0.015;

/** Last fiscal year of the statements, for information only: never used in the WACC. */
export interface PaidInterest { year: string; interest?: number | null; debt?: number | null; currency?: string }

/** Beside the field (below it in a narrow panel): what the default is worth, and the rate the company really paid. */
export function CostOfDebtNote({ base, typed, paid }: { base: number; typed: boolean; paid: PaidInterest | null }) {
  const formula = `risk-free rate + ${DEBT_SPREAD * 100} points`;
  const rate = paid && paidRate(paid.interest, paid.debt);
  return (
    <div className="flex-1 min-w-[200px] leading-tight text-2xs">
      {typed ? <div className="text-mute" data-testid="kd-note">Entered by hand. Default: {pct(base * 100, 2, false)} ({formula})</div>
        : <div className="text-warn" data-testid="kd-note">= {formula}. These {DEBT_SPREAD * 100} points are an assumption, not company data: raise them (enter a higher rate) for a heavily indebted company or one in difficulty.</div>}
      {paid && rate !== null && <div className="text-mute" data-testid="kd-paid" title="Rough estimate: interest of the year over the debt at the end of the year, which often includes leases.">
        For information, rate paid by the company: <span className="text-dim">{pct(rate * 100, 2, false)}</span> in the fiscal year ended {paid.year} (interest expense {big(paid.interest)} / total debt {big(paid.debt)} {paid.currency}). Not used in the WACC.</div>}
    </div>
  );
}
