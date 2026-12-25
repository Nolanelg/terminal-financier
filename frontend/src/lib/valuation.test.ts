import { describe, expect, it } from "vitest";
import { capm, compsValuation, dcf, ddmGordon, ddmTwoStage, gordon, median, paidRate, sensitivity, wacc, type DcfInputs } from "./valuation";

const base: DcfInputs = {
  revenue0: 1000, years: 5, growthStart: 0.1, growthEnd: 0.1, marginStart: 0.2, marginEnd: 0.2, taxRate: 0.25,
  daPct: 0.05, capexPct: 0.05, nwcPct: 0, wacc: 0.1, terminalGrowth: 0.02, terminalMethod: "gordon",
  exitMultiple: 10, netDebt: 100, minorities: 0, shares: 10, midYear: false,
};

describe("CAPM / WACC / Gordon", () => {
  it("capm", () => expect(capm(0.04, 1.2, 0.05)).toBeCloseTo(0.1, 10));
  it("wacc weights equity and after-tax debt", () => {
    // 60/40, Ke 10%, Kd 5%, tax 25% -> 0.6*0.10 + 0.4*0.05*0.75 = 0.075
    expect(wacc({ equity: 60, debt: 40, ke: 0.1, kd: 0.05, tax: 0.25 })).toBeCloseTo(0.075, 10);
  });
  it("rate paid on the debt = interest / total debt", () => expect(paidRate(50, 1000)).toBeCloseTo(0.05, 10));
  it.each([["no interest", undefined, 1000], ["interest null", null, 1000], ["no debt", 50, undefined], ["debt null", 50, null], ["zero debt", 50, 0], ["zero interest", 0, 1000],
    ["negative interest", -50, 1000], ["negative debt", 50, -1000], ["more than 20%", 201, 1000], ["less than 0.1%", 0.9, 1000], ["not a number", NaN, 1000]])(
    "no paid rate when a figure is missing or the result makes no sense: %s", (_, interest, debt) => expect(paidRate(interest, debt)).toBeNull());
  it("keeps rates that are only high or low", () => {
    expect(paidRate(200, 1000)).toBeCloseTo(0.2, 10);
    expect(paidRate(1, 1000)).toBeCloseTo(0.001, 10);
  });
  it("gordon growth", () => expect(gordon(102, 0.1, 0.02)).toBeCloseTo(1275, 8));
  it("gordon undefined when r <= g", () => expect(Number.isNaN(gordon(1, 0.02, 0.03))).toBe(true));
});

describe("DCF", () => {
  it("computes FCFF and discounting by hand for year 1", () => {
    const r = dcf(base);
    const y1 = r.rows[0];
    expect(y1.revenue).toBeCloseTo(1100, 8);
    expect(y1.ebit).toBeCloseTo(220, 8);
    // NOPAT 165 + D&A 55 - capex 55 - dNWC 0 = 165
    expect(y1.fcff).toBeCloseTo(165, 8);
    expect(y1.pv).toBeCloseTo(150, 8);
  });
  it("reconciles EV = PV(FCFF) + PV(TV) and equity bridge", () => {
    const r = dcf(base);
    const y5 = r.rows[4];
    const tv = (y5.fcff * 1.02) / (0.1 - 0.02);
    expect(r.terminalValue).toBeCloseTo(tv, 6);
    expect(r.pvTerminal).toBeCloseTo(tv / 1.1 ** 5, 6);
    const pv = r.rows.reduce((s, x) => s + x.fcff / 1.1 ** x.year, 0);
    expect(r.enterpriseValue).toBeCloseTo(pv + tv / 1.1 ** 5, 6);
    expect(r.perShare).toBeCloseTo((r.enterpriseValue - 100) / 10, 8);
  });
  it("mid-year convention raises value", () => {
    expect(dcf({ ...base, midYear: true }).perShare).toBeGreaterThan(dcf(base).perShare);
  });
  it("flags WACC <= g", () => {
    const r = dcf({ ...base, wacc: 0.02, terminalGrowth: 0.03 });
    expect(r.error).toBeTruthy();
  });
  it("exit multiple method uses EBITDA_N * multiple", () => {
    const r = dcf({ ...base, terminalMethod: "exit", exitMultiple: 8 });
    const y5 = r.rows[4];
    expect(r.terminalValue).toBeCloseTo((y5.ebit + y5.da) * 8, 6);
    expect(r.impliedPerpetualGrowth).not.toBeNull();
  });
  it("mid-year: exit TV is discounted over N years, Gordon TV over N - 0.5", () => {
    const exit = dcf({ ...base, midYear: true, terminalMethod: "exit" });
    expect(exit.pvTerminal).toBeCloseTo(exit.terminalValue / 1.1 ** 5, 6);
    const gord = dcf({ ...base, midYear: true });
    expect(gord.pvTerminal).toBeCloseTo(gord.terminalValue / 1.1 ** 4.5, 6);
  });
  it.each([true, false])("implied multiple and implied growth give back the same EV (midYear=%s)", (midYear) => {
    const g = dcf({ ...base, midYear });
    const viaExit = dcf({ ...base, midYear, terminalMethod: "exit", exitMultiple: g.impliedExitMultiple! });
    expect(viaExit.enterpriseValue).toBeCloseTo(g.enterpriseValue, 6);
    expect(viaExit.impliedPerpetualGrowth).toBeCloseTo(base.terminalGrowth, 10);
    const e = dcf({ ...base, midYear, terminalMethod: "exit", exitMultiple: 8 });
    const viaGordon = dcf({ ...base, midYear, terminalGrowth: e.impliedPerpetualGrowth! });
    expect(viaGordon.enterpriseValue).toBeCloseTo(e.enterpriseValue, 6);
  });
  it("NWC investment reduces FCFF", () => {
    expect(dcf({ ...base, nwcPct: 0.2 }).rows[0].fcff).toBeCloseTo(165 - 100 * 0.2, 8);
  });
  it("sensitivity grid is monotonic in WACC", () => {
    const g = sensitivity(base, [0.08, 0.1, 0.12], [0.01, 0.02]);
    expect(g[0][0]!).toBeGreaterThan(g[1][0]!);
    expect(g[1][0]!).toBeGreaterThan(g[2][0]!);
    expect(g[1][1]!).toBeGreaterThan(g[1][0]!);
  });
});

describe("DDM & comps", () => {
  it("gordon DDM", () => expect(ddmGordon(2, 0.08, 0.03)).toBeCloseTo(2.06 / 0.05, 8));
  it("two-stage collapses to gordon when g1 = g2", () => {
    expect(ddmTwoStage(2, 0.08, 0.03, 5, 0.03)).toBeCloseTo(ddmGordon(2, 0.08, 0.03), 6);
  });
  it("median", () => {
    expect(median([3, 1, 2])).toBe(2);
    expect(median([4, 1, 3, 2])).toBe(2.5);
    expect(median([])).toBeNull();
  });
  it("comps implied values and outlier filtering", () => {
    const c = compsValuation({ eps: 5, bookPerShare: 20, ebitda: 100, netDebt: 50, shares: 10,
      peerPE: [10, 20, 30, 999], peerPB: [1, 2, 3], peerEvEbitda: [8, 10, 12] });
    expect(c.medianPE).toBe(20);
    expect(c.byPE).toBe(100);
    expect(c.byPB).toBe(40);
    expect(c.byEvEbitda).toBeCloseTo((10 * 100 - 50) / 10, 8);
  });
});

describe("DCF with missing data", () => {
  it.each([["marginStart", null], ["marginEnd", undefined], ["marginStart", NaN]])("gives no value at all when %s is %s", (k, v) => {
    const r = dcf({ ...base, [k as string]: v });
    expect(r.perShare).toBeNaN();
    expect(r.enterpriseValue).toBeNaN();
    expect(r.error).toMatch(/operating margin is missing/i);
  });
  it.each([0, -0.05])("accepts an operating margin of %s", (v) => {
    const r = dcf({ ...base, marginStart: v, marginEnd: 0.2 });
    expect(Number.isFinite(r.perShare)).toBe(true);
    expect(r.error).toBeUndefined();
  });
  it.each([null, undefined, NaN, 0])("gives no value at all when revenue is %s", (v) => {
    const r = dcf({ ...base, revenue0: v as number });
    expect(r.perShare).toBeNaN();
    expect(r.enterpriseValue).toBeNaN();
    expect(r.error).toMatch(/revenue is missing/i);
  });
  it.each([null, undefined, NaN, 0])("keeps the enterprise value but gives no value per share when shares are %s", (v) => {
    const r = dcf({ ...base, shares: v as number });
    expect(r.perShare).toBeNaN();
    expect(r.enterpriseValue).toBeCloseTo(dcf(base).enterpriseValue, 8);
    expect(r.error).toMatch(/number of shares is missing/i);
    expect(sensitivity({ ...base, shares: v as number }, [0.1], [0.02])).toEqual([[null]]);
  });
});
