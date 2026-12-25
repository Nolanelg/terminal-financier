/**
 * Valuation engine - pure functions, unit-tested (valuation.test.ts).
 *
 * Formulas (all rates as decimals):
 *  CAPM          Ke = rf + beta * ERP
 *  WACC          = E/(D+E) * Ke + D/(D+E) * Kd * (1 - t)
 *  Rate paid     = interest expense / total debt          shown for information, not used in the WACC
 *  FCFF_t        = EBIT_t * (1 - t) + D&A_t - Capex_t - dNWC_t
 *  PV            = sum FCFF_t / (1 + WACC)^(t - m)        m = 0.5 with mid-year convention
 *  TV (Gordon)   = FCFF_N * (1 + g) / (WACC - g)          requires WACC > g
 *  TV (exit)     = EBITDA_N * multiple
 *  PV(TV)        Gordon: TV / (1 + WACC)^(N - m)          its cash flows are mid-year too
 *                exit:   TV / (1 + WACC)^N                sale at the end of year N, whatever m
 *  EV            = PV(FCFF) + PV(TV)
 *  Implied multiple (Gordon) = TV * (1 + WACC)^m / EBITDA_N
 *  Implied growth (exit)     = (TV' * WACC - FCFF_N) / (TV' + FCFF_N)   with TV' = TV / (1 + WACC)^m
 *  Equity        = EV - net debt - minorities ; per share = Equity / diluted shares
 *  Gordon DDM    P = D0 * (1 + g) / (r - g)
 *  2-stage DDM   high growth g1 for n years, then g2 forever
 */

export interface DcfInputs {
  revenue0: number; // last fiscal year revenue
  years: number; // explicit forecast horizon
  growthStart: number; // revenue growth in year 1
  growthEnd: number; // revenue growth in final year (linear fade)
  marginStart: number; // EBIT margin year 1
  marginEnd: number; // EBIT margin final year
  taxRate: number;
  daPct: number; // D&A as % of revenue
  capexPct: number; // capex as % of revenue
  nwcPct: number; // change in NWC as % of change in revenue
  wacc: number;
  terminalGrowth: number;
  terminalMethod: "gordon" | "exit";
  exitMultiple: number; // EV/EBITDA used if terminalMethod = exit
  netDebt: number;
  minorities: number;
  shares: number;
  midYear: boolean;
}

export interface DcfYear {
  year: number;
  growth: number;
  revenue: number;
  ebit: number;
  margin: number;
  nopat: number;
  da: number;
  capex: number;
  dNwc: number;
  fcff: number;
  discount: number;
  pv: number;
}

export interface DcfResult {
  rows: DcfYear[];
  pvFcff: number;
  terminalValue: number;
  pvTerminal: number;
  enterpriseValue: number;
  equityValue: number;
  perShare: number;
  tvShareOfEv: number;
  impliedExitMultiple: number | null;
  impliedPerpetualGrowth: number | null;
  error?: string;
}

const lerp = (a: number, b: number, k: number) => a + (b - a) * k;

export function capm(rf: number, beta: number, erp: number): number {
  return rf + beta * erp;
}

export function wacc(p: { equity: number; debt: number; ke: number; kd: number; tax: number }): number {
  const v = p.equity + p.debt;
  if (v <= 0) return NaN;
  return (p.equity / v) * p.ke + (p.debt / v) * p.kd * (1 - p.tax);
}

/** Rate paid on the debt, or null when a figure is missing or the result makes no sense (outside 0.1% to 20%). */
export function paidRate(interest: number | null | undefined, debt: number | null | undefined): number | null {
  if (!interest || !debt || interest < 0 || debt < 0) return null;
  const rate = interest / debt;
  return rate >= 0.001 && rate <= 0.2 ? rate : null;
}

export function gordon(cashflowNext: number, rate: number, growth: number): number {
  if (rate <= growth) return NaN;
  return cashflowNext / (rate - growth);
}

export const DCF_UNSUITED = "DCF non adapté aux banques et aux assurances";

/** No value at all, and the reason why. */
export function noDcf(error: string): DcfResult {
  return {
    rows: [], pvFcff: NaN, terminalValue: NaN, pvTerminal: NaN, enterpriseValue: NaN, equityValue: NaN, perShare: NaN,
    tvShareOfEv: NaN, impliedExitMultiple: null, impliedPerpetualGrowth: null, error,
  };
}

export function dcf(i: DcfInputs): DcfResult {
  const rows: DcfYear[] = [];
  if (!(i.revenue0 > 0)) return noDcf("DCF not computed: revenue is missing (or zero) in the latest annual statements.");
  if (!Number.isFinite(i.marginStart) || !Number.isFinite(i.marginEnd))
    return noDcf("DCF not computed: the operating margin is missing in the latest annual statements. You can enter it under EBIT margin Y1 and EBIT margin Yn.");
  const n = Math.max(1, Math.round(i.years));
  const m = i.midYear ? 0.5 : 0;
  let rev = i.revenue0;
  let pvSum = 0;
  for (let t = 1; t <= n; t++) {
    const k = n === 1 ? 1 : (t - 1) / (n - 1);
    const g = lerp(i.growthStart, i.growthEnd, k);
    const margin = lerp(i.marginStart, i.marginEnd, k);
    const prev = rev;
    rev = prev * (1 + g);
    const ebit = rev * margin;
    const nopat = ebit * (1 - i.taxRate);
    const da = rev * i.daPct;
    const capex = rev * i.capexPct;
    const dNwc = (rev - prev) * i.nwcPct;
    const fcff = nopat + da - capex - dNwc;
    const discount = 1 / Math.pow(1 + i.wacc, t - m);
    const pv = fcff * discount;
    pvSum += pv;
    rows.push({ year: t, growth: g, revenue: rev, ebit, margin, nopat, da, capex, dNwc, fcff, discount, pv });
  }
  const last = rows[rows.length - 1];
  const ebitdaN = last.ebit + last.da;
  let tv: number;
  let error: string | undefined;
  if (i.terminalMethod === "gordon") {
    if (i.wacc <= i.terminalGrowth) {
      error = "WACC must exceed the terminal growth rate (Gordon model undefined).";
      tv = NaN;
    } else tv = gordon(last.fcff * (1 + i.terminalGrowth), i.wacc, i.terminalGrowth);
  } else {
    tv = ebitdaN * i.exitMultiple;
  }
  const pvTv = tv / Math.pow(1 + i.wacc, i.terminalMethod === "gordon" ? n - m : n);
  const ev = pvSum + pvTv;
  const eq = ev - i.netDebt - i.minorities;
  const perShare = i.shares > 0 ? eq / i.shares : NaN;
  if (!(i.shares > 0) && !error) error = "No value per share: the number of shares is missing. You can enter it under Diluted shares.";
  // cross-checks: the parameter that would give the same PV(TV) with the other terminal method
  const half = Math.pow(1 + i.wacc, m);
  const impliedExitMultiple = i.terminalMethod === "gordon" && ebitdaN > 0 && Number.isFinite(tv) ? (tv * half) / ebitdaN : null;
  const tvMid = tv / half;
  const impliedPerpetualGrowth =
    i.terminalMethod === "exit" && tvMid + last.fcff !== 0 ? (tvMid * i.wacc - last.fcff) / (tvMid + last.fcff) : null;
  return {
    rows,
    pvFcff: pvSum,
    terminalValue: tv,
    pvTerminal: pvTv,
    enterpriseValue: ev,
    equityValue: eq,
    perShare,
    tvShareOfEv: ev !== 0 ? pvTv / ev : NaN,
    impliedExitMultiple,
    impliedPerpetualGrowth,
    error,
  };
}

/** Sensitivity grid of per-share value: rows = WACC values, cols = terminal growth (or exit multiples). */
export function sensitivity(
  base: DcfInputs,
  rowsVals: number[],
  colVals: number[],
  colKey: "terminalGrowth" | "exitMultiple" = "terminalGrowth",
): (number | null)[][] {
  return rowsVals.map((w) =>
    colVals.map((c) => {
      const r = dcf({ ...base, wacc: w, [colKey]: c });
      return Number.isFinite(r.perShare) && !r.error ? r.perShare : null;
    }),
  );
}

export function ddmGordon(d0: number, r: number, g: number): number {
  return gordon(d0 * (1 + g), r, g);
}

export function ddmTwoStage(d0: number, r: number, g1: number, n: number, g2: number): number {
  if (r <= g2) return NaN;
  let pv = 0;
  let d = d0;
  for (let t = 1; t <= n; t++) {
    d *= 1 + g1;
    pv += d / Math.pow(1 + r, t);
  }
  const tv = (d * (1 + g2)) / (r - g2);
  return pv + tv / Math.pow(1 + r, n);
}

export function median(xs: number[]): number | null {
  const v = xs.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}

export interface CompsInputs {
  eps: number | null;
  bookPerShare: number | null;
  ebitda: number | null;
  netDebt: number | null;
  shares: number | null;
  peerPE: number[];
  peerPB: number[];
  peerEvEbitda: number[];
}

export function compsValuation(c: CompsInputs) {
  const pe = median(c.peerPE.filter((x) => x > 0 && x < 200));
  const pb = median(c.peerPB.filter((x) => x > 0 && x < 100));
  const ev = median(c.peerEvEbitda.filter((x) => x > 0 && x < 100));
  const byPE = pe !== null && c.eps !== null && c.eps > 0 ? pe * c.eps : null;
  const byPB = pb !== null && c.bookPerShare !== null && c.bookPerShare > 0 ? pb * c.bookPerShare : null;
  const byEv =
    ev !== null && c.ebitda !== null && c.ebitda > 0 && c.shares && c.netDebt !== null
      ? (ev * c.ebitda - c.netDebt) / c.shares
      : null;
  return { medianPE: pe, medianPB: pb, medianEvEbitda: ev, byPE, byPB, byEvEbitda: byEv };
}

/** Upside of an intrinsic value vs market price, in %. */
export function upside(value: number, price: number | null | undefined): number | null {
  if (!price || !Number.isFinite(value)) return null;
  return (value / price - 1) * 100;
}
