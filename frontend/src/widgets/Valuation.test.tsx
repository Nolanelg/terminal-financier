import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

const env: Record<string, unknown> = {};
vi.mock("@/lib/hooks", () => ({
  useEnv: (path: string | null) => {
    const key = Object.keys(env).find((k) => path?.includes(k));
    const data = key ? env[key] : undefined;
    return { data, isLoading: false, isError: !!path && !data, error: new Error("HTTP 429"), refetch: () => {} };
  },
}));
import Valuation from "./Valuation";
import Security from "./Security";
import { dcf, type DcfInputs } from "@/lib/valuation";

const SCENARIO: DcfInputs = {
  revenue0: 1000, years: 5, growthStart: 0.04, growthEnd: 0.03, marginStart: 0.2, marginEnd: 0.2, taxRate: 0.25, daPct: 0.04, capexPct: 0.04,
  nwcPct: 0.05, wacc: 0.09, terminalGrowth: 0.02, terminalMethod: "gordon", exitMultiple: 12, netDebt: 100, minorities: 0, shares: 10, midYear: true,
};

const P = "2025-12-31";
const prov = { source: "Yahoo Finance", source_id: "yahoo", fetched_at: "2026-12-22T00:00:00Z", timeliness: "historical", status: "ok", cached: false };
const fin = (over: { revenue?: number | null; shares?: number; currency?: string; debt?: number } = {}) => ({
  provenance: prov, errors: [],
  data: {
    currency: over.currency ?? "EUR", periods: [P], line_sources: { TotalRevenue: "Yahoo Finance: cost of revenue + gross profit" },
    ratios: { [P]: { revenue: over.revenue === undefined ? 1000 : over.revenue, operating_margin: 20, effective_tax_rate: 25, net_debt: 100, revenue_growth: 5 } },
    statements: { income: {}, cashflow: {}, balance: "shares" in over && !over.shares ? {} : { OrdinarySharesNumber: { [P]: over.shares ?? 10 }, StockholdersEquity: { [P]: 500 }, TotalDebt: { [P]: over.debt ?? 0 } } },
  },
});
const panel = { i: "p", type: "valuation", x: 0, y: 0, w: 1, h: 1, config: {} } as never;
afterEach(() => { cleanup(); for (const k of Object.keys(env)) delete env[k]; });

describe("Valuation panel", () => {
  it("works from the statements alone when the company profile is refused", () => {
    env["/financials"] = fin();
    render(<Valuation panel={panel} />);
    expect(screen.queryByText(/none available/)).toBeNull();
    expect(screen.getByTestId("dcf-value").textContent).toMatch(/^\d/);
  });
  it("shows no value but names the missing revenue", () => {
    env["/financials"] = fin({ revenue: null });
    render(<Valuation panel={panel} />);
    expect(screen.getByTestId("dcf-value").textContent).toBe("—");
    expect(screen.getByRole("alert").textContent).toMatch(/revenue is missing/i);
  });
  it("shows no value but names the missing number of shares", () => {
    env["/financials"] = fin({ shares: 0 });
    render(<Valuation panel={panel} />);
    expect(screen.getByTestId("dcf-value").textContent).toBe("—");
    expect(screen.getByRole("alert").textContent).toMatch(/number of shares is missing/i);
    fireEvent.click(screen.getByText("Sensitivity"));
    expect(screen.getByRole("alert").textContent).toMatch(/number of shares is missing/i);
  });
  it("does not use ordinary shares for an ADR", () => {
    env["/financials"] = fin();
    env["/profile"] = { provenance: prov, errors: [], data: { name: "X", price: 5, currency: "USD", stats: { shares_note: "ADR: ratio unknown" }, valuation: {}, fundamentals_ttm: {}, dividends: {} } };
    render(<Valuation panel={panel} />);
    expect(screen.getByRole("alert").textContent).toMatch(/ADR: ratio unknown/);
  });
});

const EURUSD = { from: "USD", price_currency: "EUR", quote_currency: "EUR", rate: 1.25, per_share: 0.8, pair: "EURUSD=X", as_of: 1797948067 };
const GBPUSD = { from: "USD", price_currency: "GBp", quote_currency: "GBP", rate: 1.25, per_share: 80, pair: "GBPUSD=X", as_of: 1797948067 };
type Over = { currency?: string; price?: number; fx?: unknown; mcap?: number | null; eps?: number; pe?: number };
const profile = (o: Over = {}) => ({
  provenance: prov, errors: [],
  data: {
    name: "X", price: o.price ?? 100, currency: o.currency ?? "EUR", fx: o.fx,
    stats: { market_cap: o.mcap === undefined ? 1000 : o.mcap }, valuation: { pe_ttm: o.pe }, fundamentals_ttm: { eps_ttm: o.eps }, dividends: {},
  },
});
const num = (s: string | null | undefined) => Number((s ?? "").replace(/,/g, "").match(/-?\d+(\.\d+)?/)?.[0]);
const text = (id: string) => screen.getByTestId(id).textContent ?? "";
/** Text of the value cell that follows a label in a key/value list. */
const kv = (label: string) => screen.getByText(label, { selector: "div" }).nextSibling?.textContent ?? "";

describe("Valuation panel with statements and price in two currencies", () => {
  it("shows both amounts, the dated rate, and compares in the price currency", () => {
    env["/financials"] = fin({ currency: "USD" });
    env["/profile"] = profile({ fx: EURUSD });
    render(<Valuation panel={panel} />);
    const usd = num(text("dcf-value")), eur = num(text("dcf-converted"));
    expect(text("dcf-value")).toMatch(/USD/);
    expect(text("dcf-converted")).toMatch(/EUR/);
    expect(eur).toBeCloseTo(usd * 0.8, 1);
    expect(num(text("dcf-upside"))).toBeCloseTo(eur - 100, 1); // price = 100 EUR
    expect(text("fx-rate")).toMatch(/1 EUR = 1\.2500 USD.*2026-12-22/);
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("compares a price in pence with a value in pence", () => {
    env["/financials"] = fin({ currency: "USD" });
    env["/profile"] = profile({ currency: "GBp", price: 10000, fx: GBPUSD });
    render(<Valuation panel={panel} />);
    const usd = num(text("dcf-value")), pence = num(text("dcf-converted"));
    expect(text("dcf-converted")).toMatch(/GBp/);
    expect(pence / (usd * 80)).toBeCloseTo(1, 3);
    expect(num(text("dcf-upside"))).toBeCloseTo((pence / 10000 - 1) * 100, 1);
    expect(text("fx-rate")).toMatch(/1 GBP = 1\.2500 USD.*1 GBP = 100 GBp/);
  });
  it("gives no percentage but a message when the rate is unavailable", () => {
    env["/financials"] = fin({ currency: "USD" });
    env["/profile"] = profile({ fx: { ...EURUSD, rate: null, per_share: null, as_of: null } });
    env["/peers"] = { provenance: prov, errors: [], data: [{ symbol: "Z", pe: 10, pb: 2 }] };
    const withScenario = { ...(panel as object), config: { scenarios: [{ name: "Base", inputs: SCENARIO }] } } as never;
    render(<Valuation panel={withScenario} />);
    expect(text("dcf-value")).toMatch(/^\d.*USD/);
    expect(text("dcf-upside")).toBe("—");
    expect(screen.getByRole("alert").textContent).toMatch(/exchange rate.*unavailable/i);
    fireEvent.click(screen.getByText("Scenarios"));
    expect(text("scenario-upside")).toBe("—");
    fireEvent.click(screen.getByText("Sensitivity"));
    expect(screen.getAllByTestId("sens-cell").every((c) => !c.style.background)).toBe(true);
    fireEvent.click(screen.getByText("Comps"));
    expect(text("pb-upside")).toBe("—");
    expect(text("pe-upside")).toBe("—");
  });
  it("converts the sensitivity grid and the scenarios", () => {
    env["/financials"] = fin({ currency: "USD" });
    env["/profile"] = profile({ fx: EURUSD });
    const withScenario = { ...(panel as object), config: { scenarios: [{ name: "Base", inputs: SCENARIO }] } } as never;
    render(<Valuation panel={withScenario} />);
    const eur = num(text("dcf-converted"));
    fireEvent.click(screen.getByText("Sensitivity"));
    const centre = screen.getAllByTestId("sens-cell")[12].textContent ?? "";
    expect(num(centre)).toBe(eur);
    expect(centre).toMatch(/EUR.*USD/);
    fireEvent.click(screen.getByText("Scenarios"));
    const v = dcf(SCENARIO).perShare * 0.8;
    expect(num(text("scenario-value"))).toBeCloseTo(v, 1);
    expect(text("scenario-value")).toMatch(/EUR.*USD/);
    expect(num(text("scenario-upside"))).toBeCloseTo(v - 100, 1);
  });
  it("converts book value but not EPS, already in the price currency", () => {
    env["/financials"] = fin({ currency: "USD" });
    // P/E 12.5 at 100 EUR: earnings of 8 EUR per share, whatever the currency of the EPS published by Yahoo
    env["/profile"] = profile({ fx: EURUSD, eps: 10, pe: 12.5 });
    env["/peers"] = { provenance: prov, errors: [], data: [{ symbol: "Z", pe: 10, pb: 2 }] };
    render(<Valuation panel={panel} />);
    fireEvent.click(screen.getByText("Comps"));
    expect(text("pe-value")).toMatch(/^80\.00 EUR/); // 10 x 8 EUR
    expect(text("pe-upside")).toBe("-20.00%");
    expect(text("pb-value")).toMatch(/^80\.00 EUR.*100\.00 USD/); // 2 x 50 USD
    expect(text("pb-upside")).toBe("-20.00%");
  });
  it("does not change anything when both are in the same currency", () => {
    env["/financials"] = fin();
    env["/profile"] = profile({ eps: 8, pe: 12.4 });
    env["/peers"] = { provenance: prov, errors: [], data: [{ symbol: "Z", pe: 10, pb: 1 }] };
    render(<Valuation panel={panel} />);
    expect(screen.queryByTestId("dcf-converted")).toBeNull();
    expect(screen.queryByTestId("fx-rate")).toBeNull();
    expect(num(text("dcf-upside"))).toBeCloseTo(num(text("dcf-value")) - 100, 1);
    fireEvent.click(screen.getByText("Comps"));
    expect(text("pe-value")).toBe("80.00"); // published EPS used as is
    expect(text("pb-value")).toBe("50.00");
  });
});

describe("WACC tab", () => {
  const button = () => screen.getByText(/Use this WACC/) as HTMLButtonElement;
  it("puts market cap and debt in the same currency", () => {
    env["/financials"] = fin({ currency: "USD", debt: 1250 });
    env["/profile"] = profile({ mcap: 1000, fx: EURUSD }); // 1000 EUR = 1250 USD
    render(<Valuation panel={panel} />);
    fireEvent.click(screen.getByText("WACC", { selector: "button" }));
    expect(kv("E / (D+E)")).toBe("50.0%");
    expect(kv("Equity (market cap)")).toMatch(/1\.00K EUR.*1\.25K USD/);
    expect(button().disabled).toBe(false);
  });
  it("labels a London market cap in pounds, not pence", () => {
    env["/financials"] = fin({ currency: "USD", debt: 1250 });
    env["/profile"] = profile({ currency: "GBp", mcap: 1000, fx: GBPUSD });
    render(<Valuation panel={panel} />);
    fireEvent.click(screen.getByText("WACC", { selector: "button" }));
    expect(kv("Equity (market cap)")).toMatch(/1\.00K GBP.*1\.25K USD/);
    expect(kv("E / (D+E)")).toBe("50.0%");
  });
  it.each([
    ["market cap", { mcap: null }, "EUR", /market cap.*unavailable/i],
    ["exchange rate", { fx: { ...EURUSD, rate: null, per_share: null } }, "USD", /exchange rate.*unavailable/i],
  ])("computes nothing without the %s", (_, over, currency, message) => {
    env["/financials"] = fin({ currency, debt: 1250 });
    env["/profile"] = profile(over as Over);
    render(<Valuation panel={panel} />);
    fireEvent.click(screen.getByText("WACC", { selector: "button" }));
    expect(kv("WACC")).toBe("—");
    expect(kv("E / (D+E)")).toBe("—");
    expect(button().disabled).toBe(true);
    expect(screen.getByTestId("wacc-missing").textContent).toMatch(message);
  });
});

describe("Security panel", () => {
  it("says what is unavailable on a partial page", () => {
    env["/profile"] = {
      provenance: { ...prov, source: "Yahoo price history", timeliness: "unspecified", status: "partial" }, errors: [],
      data: {
        symbol: "MC.PA", name: "LVMH", price: 369, currency: "EUR", type: "EQUITY", partial: true, unavailable: ["analyst opinions", "shareholders"],
        stats: { market_cap: 1.8e11, high_52w: 654 }, valuation: { basis: P, pe_fy: 16.7 }, fundamentals_ttm: {}, dividends: {}, officers: [],
        latest_annual: { period: P, revenue: 80.8e9 }, ownership: { top_institutions: [], insiders: [] },
        analysts: { distribution: {}, earnings_trend: [] }, earnings: { next_dates: [], history: [] },
      },
    };
    render(<Security panel={panel} />);
    expect(screen.getByRole("status").textContent).toMatch(/analyst opinions, shareholders/);
    expect(screen.getByText("P/E (FY)").nextSibling?.textContent).toBe("16.7");
    expect(screen.getByText(/Fundamentals FY 2025-12-31/)).toBeTruthy();
    expect(screen.getByText(/price history/i)).toBeTruthy();
  });
});
