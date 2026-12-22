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
const fin = (over: { revenue?: number | null; shares?: number; currency?: string; margin?: number | null; debt?: number } = {}) => ({
  provenance: prov, errors: [],
  data: {
    currency: over.currency ?? "EUR", periods: [P], line_sources: { TotalRevenue: "Yahoo Finance: cost of revenue + gross profit" },
    ratios: { [P]: { revenue: over.revenue === undefined ? 1000 : over.revenue, operating_margin: over.margin === undefined ? 20 : over.margin, effective_tax_rate: 25, net_debt: 100, revenue_growth: 5 } },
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
type Over = { shares?: number; dividends?: object; unsuited?: string | null; currency?: string; price?: number; fx?: unknown; mcap?: number | null; eps?: number; pe?: number };
const profile = (o: Over = {}) => ({
  provenance: prov, errors: [],
  data: {
    name: "X", price: o.price ?? 100, currency: o.currency ?? "EUR", fx: o.fx,
    stats: { shares_outstanding: o.shares, market_cap: o.mcap === undefined ? 1000 : o.mcap }, valuation: { pe_ttm: o.pe }, fundamentals_ttm: { eps_ttm: o.eps }, dividends: o.dividends ?? {}, dcf_unsuited: o.unsuited ?? null,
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

const d0 = () => screen.getByLabelText(/Last annual DPS/) as HTMLInputElement;
describe("DDM tab", () => {
  const open = (over: Over) => {
    env["/financials"] = fin({ currency: "USD" });
    env["/profile"] = profile(over);
    render(<Valuation panel={panel} />);
    fireEvent.click(screen.getByText("DDM", { selector: "button" }));
  };
  it("starts from the dividend in the unit of the price and says where it comes from", () => {
    open({ currency: "GBp", price: 3795.5, fx: GBPUSD, dividends: { rate: 1.2, trailing_rate: 1.544,
      per_share: { amount: 120, currency: "GBp", basis: "announced", published: 1.2, published_currency: "GBP" } } });
    expect(kv("Gordon: D0(1+g)/(r−g)")).toMatch(/2,472\.00.*-34\.87%/); // 120 x 1.03 / 0.05
    expect(text("d0-origin")).toMatch(/1\.20 GBP.*120\.00 GBp/);
  });
  it("keeps the trailing dividend when it is in the unit of the price", () => {
    open({ currency: "USD", price: 343, dividends: { rate: 1.08, trailing_rate: 1.06,
      per_share: { amount: 1.06, currency: "USD", basis: "trailing", published: 1.06, published_currency: "USD" } } });
    expect(num(kv("Gordon: D0(1+g)/(r−g)"))).toBeCloseTo(1.06 * 1.03 / 0.05, 1);
    expect(screen.queryByTestId("d0-origin")).toBeNull();
  });
  it("does not use a dividend in another unit when none can be compared", () => {
    open({ currency: "GBp", price: 3795.5, fx: GBPUSD, dividends: { rate: null, trailing_rate: 1.544, per_share: null } });
    expect(screen.getByText(/enter D0 manually/)).toBeTruthy();
  });
  it.each([
    ["none is published", { per_share: null }],
    ["it is zero", { per_share: { amount: 0, currency: "USD", basis: "trailing", published: 0, published_currency: "USD" } }],
  ])("computes nothing until the dividend is entered when %s", (_, dividends) => {
    open({ currency: "USD", dividends });
    expect(kv("Gordon: D0(1+g)/(r−g)").trim()).toBe("—");
    expect(kv("Two-stage DDM").trim()).toBe("—");
    expect(screen.getByRole("status").textContent).toMatch(/dividend missing.*enter D0/i);
    fireEvent.change(d0(), { target: { value: "2" } });
    expect(num(kv("Gordon: D0(1+g)/(r−g)"))).toBeCloseTo(2 * 1.03 / 0.05, 2);
    expect(screen.queryByRole("status")).toBeNull();
    fireEvent.change(d0(), { target: { value: "" } });
    expect(kv("Gordon: D0(1+g)/(r−g)").trim()).toBe("—");
  });
  it("does not keep the dividend of the previous company", () => {
    env["/financials"] = fin({ currency: "USD" });
    env["/AAPL/profile"] = profile({ currency: "USD", dividends: { per_share: { amount: 1.06, currency: "USD", basis: "trailing", published: 1.06, published_currency: "USD" } } });
    env["/AMZN/profile"] = profile({ currency: "USD", dividends: { per_share: null } });
    const at = (symbol: string) => ({ i: "p", type: "valuation", x: 0, y: 0, w: 1, h: 1, config: { symbol } }) as never;
    const view = render(<Valuation panel={at("AAPL")} />);
    fireEvent.click(screen.getByText("DDM", { selector: "button" }));
    expect(d0().value).toBe("1.06");
    view.rerender(<Valuation panel={at("AMZN")} />);
    expect(d0().value).toBe("");
    expect(kv("Gordon: D0(1+g)/(r−g)").trim()).toBe("—");
  });
});

describe("Missing operating margin", () => {
  it("is named and can be entered, never replaced by 15%", () => {
    env["/financials"] = fin({ margin: null });
    env["/profile"] = profile({ shares: 10 });
    render(<Valuation panel={panel} />);
    const y1 = screen.getByLabelText(/EBIT margin Y1/) as HTMLInputElement, yn = screen.getByLabelText(/EBIT margin Yn/) as HTMLInputElement;
    expect([y1.value, yn.value]).toEqual(["", ""]);
    expect(text("dcf-value")).toBe("—");
    expect(screen.getByRole("alert").textContent).toMatch(/operating margin is missing.*EBIT margin/i);
    fireEvent.change(y1, { target: { value: "20" } });
    expect(text("dcf-value")).toBe("—"); // both ends of the path are needed
    fireEvent.change(yn, { target: { value: "20" } });
    expect(num(text("dcf-value"))).toBeGreaterThan(0);
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.change(yn, { target: { value: "" } });
    expect(text("dcf-value")).toBe("—"); // an emptied field is missing, not 0
  });
});

describe("Banks and insurers", () => {
  const MESSAGE = /DCF non adapté aux banques et aux assurances/;
  it("show a message instead of a value, saved scenarios included", () => {
    env["/financials"] = fin();
    env["/profile"] = profile({ shares: 10, unsuited: "Banks - Diversified" });
    render(<Valuation panel={{ ...(panel as object), config: { scenarios: [{ name: "Base", inputs: SCENARIO }] } } as never} />);
    expect(text("dcf-value")).toBe("—");
    expect(screen.getByRole("alert").textContent).toMatch(MESSAGE);
    for (const tab of ["DCF", "Sensitivity", "Scenarios"]) {
      fireEvent.click(screen.getByText(tab, { selector: "button" }));
      expect(text("dcf-unsuited")).toMatch(/Banks - Diversified/);
      expect(screen.queryByTestId("sens-cell")).toBeNull();
      expect(screen.queryByTestId("scenario-value")).toBeNull();
      expect(screen.queryByText("Enterprise value")).toBeNull();
    }
    fireEvent.click(screen.getByText("DDM", { selector: "button" }));
    expect(screen.queryByTestId("dcf-unsuited")).toBeNull();
    expect(screen.getByText("Two-stage DDM")).toBeTruthy();
  });
  it("other financial companies keep their DCF", () => {
    env["/financials"] = fin();
    env["/profile"] = profile({ shares: 10, unsuited: null });
    render(<Valuation panel={panel} />);
    expect(num(text("dcf-value"))).toBeGreaterThan(0);
    expect(screen.queryByText(MESSAGE)).toBeNull();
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
