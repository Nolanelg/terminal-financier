import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";

const env: Record<string, unknown> = {};
vi.mock("@/lib/hooks", () => ({
  useEnv: (path: string | null) => {
    const key = Object.keys(env).find((k) => path?.includes(k));
    const data = key ? env[key] : undefined;
    return { data, isLoading: false, isPlaceholderData: !!env.placeholder, isError: !!path && !data && !env.loading, error: new Error("HTTP 429"), refetch: () => {} };
  },
}));
import Valuation from "./Valuation";
import Security from "./Security";
import { dcf, type DcfInputs } from "@/lib/valuation";
import { useTerminal } from "@/state/store";

const SCENARIO: DcfInputs = {
  revenue0: 1000, years: 5, growthStart: 0.04, growthEnd: 0.03, marginStart: 0.2, marginEnd: 0.2, taxRate: 0.25, daPct: 0.04, capexPct: 0.04,
  nwcPct: 0.05, wacc: 0.09, terminalGrowth: 0.02, terminalMethod: "gordon", exitMultiple: 12, netDebt: 100, minorities: 0, shares: 10, midYear: true,
};

const P = "2025-12-31";
const prov = { source: "Yahoo Finance", source_id: "yahoo", fetched_at: "2026-12-22T00:00:00Z", timeliness: "historical", status: "ok", cached: false };
const fin = (over: { revenue?: number | null; shares?: number; currency?: string; margin?: number | null; tax?: number | null; netDebt?: number | null; debt?: number | null; interest?: number | null } = {}) => ({
  provenance: prov, errors: [],
  data: {
    currency: over.currency ?? "EUR", periods: [P], line_sources: { TotalRevenue: "Yahoo Finance: cost of revenue + gross profit" },
    ratios: { [P]: { revenue: over.revenue === undefined ? 1000 : over.revenue, operating_margin: over.margin === undefined ? 20 : over.margin, effective_tax_rate: over.tax === undefined ? 25 : over.tax, net_debt: over.netDebt === undefined ? 100 : over.netDebt, revenue_growth: 5 } },
    statements: { income: over.interest === undefined ? {} : { InterestExpense: { [P]: over.interest } }, cashflow: {}, balance: "shares" in over && !over.shares ? {} : { OrdinarySharesNumber: { [P]: over.shares ?? 10 }, StockholdersEquity: { [P]: 500 }, ...(over.debt === null ? {} : { TotalDebt: { [P]: over.debt ?? 0 } }) } },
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
type Over = { shares?: number; dividends?: object; unsuited?: string | null; currency?: string; price?: number; fx?: unknown; mcap?: number | null; eps?: number; pe?: number; beta?: number | null };
const profile = (o: Over = {}) => ({
  provenance: prov, errors: [],
  data: {
    name: "X", price: o.price ?? 100, currency: o.currency ?? "EUR", fx: o.fx,
    stats: { shares_outstanding: o.shares, market_cap: o.mcap === undefined ? 1000 : o.mcap, beta: o.beta }, valuation: { pe_ttm: o.pe }, fundamentals_ttm: { eps_ttm: o.eps }, dividends: o.dividends ?? {}, dcf_unsuited: o.unsuited ?? null,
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
    const withScenario = { ...(panel as object), config: { scenarios: [{ name: "Base", symbol: "AAPL", inputs: SCENARIO }] } } as never;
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
    const withScenario = { ...(panel as object), config: { scenarios: [{ name: "Base", symbol: "AAPL", inputs: SCENARIO }] } } as never;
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

const field = (label: RegExp) => screen.getByLabelText(label) as HTMLInputElement;
const openTab = (name: string) => fireEvent.click(screen.getByText(name, { selector: "button" }));

describe("Missing tax rate", () => {
  it("keeps 25% but says it is an assumption, until it is changed", () => {
    env["/financials"] = fin({ tax: null });
    env["/profile"] = profile({ shares: 10 });
    render(<Valuation panel={panel} />);
    expect(field(/Tax rate/).value).toBe("25");
    expect(num(text("dcf-value"))).toBeGreaterThan(0);
    expect(text("tax-default")).toMatch(/default assumption.*not company data/i);
    fireEvent.change(field(/Tax rate/), { target: { value: "21" } });
    expect(screen.queryByTestId("tax-default")).toBeNull();
    fireEvent.click(screen.getByText("Reset to seed"));
    expect(screen.getByTestId("tax-default")).toBeTruthy();
  });
  it("says nothing when the company's own rate is 25%", () => {
    env["/financials"] = fin({ tax: 25 });
    env["/profile"] = profile({ shares: 10 });
    render(<Valuation panel={panel} />);
    expect(field(/Tax rate/).value).toBe("25");
    expect(screen.queryByTestId("tax-default")).toBeNull();
  });
});

describe("Tax rate and beta of the WACC tab", () => {
  const at = (symbol: string) => ({ i: "p", type: "valuation", x: 0, y: 0, w: 1, h: 1, config: { symbol } }) as never;
  const company = (symbol: string, tax: number | null, beta: number | null, debt = 1000) => {
    env[`/${symbol}/financials`] = fin({ tax, debt });
    env[`/${symbol}/profile`] = profile({ shares: 10, beta }); // market cap: 1000
  };
  const values = () => ({ tax: field(/Tax rate/).value, beta: field(/Beta/).value });
  const open = (symbol: string) => {
    const view = render(<Valuation panel={at(symbol)} />);
    openTab("WACC");
    return { show: (s: string) => view.rerender(<Valuation panel={at(s)} />) };
  };

  it("start from the company's figures, with the same tax rate as the DCF", () => {
    company("AAPL", 30, 1.244);
    render(<Valuation panel={at("AAPL")} />);
    const inDcf = field(/Tax rate/).value;
    openTab("WACC");
    expect(values()).toEqual({ tax: inDcf, beta: "1.24" });
    expect(inDcf).toBe("30");
    expect(num(kv("WACC"))).toBeCloseTo(7.195, 1); // half equity at 4.2% + 1.24 x 5%, half debt at 5.7% x (1 - 30%)
    expect(screen.queryByTestId("tax-default")).toBeNull();
  });
  it("keep 25% when the rate is missing, with the same warning as the DCF until it is changed", () => {
    company("AAPL", null, 1.2);
    render(<Valuation panel={at("AAPL")} />);
    const warning = text("tax-default");
    openTab("WACC");
    expect(values().tax).toBe("25");
    expect(text("tax-default")).toBe(warning);
    fireEvent.change(field(/Tax rate/), { target: { value: "21" } });
    expect(screen.queryByTestId("tax-default")).toBeNull();
  });
  it("follow the stock, even after a manual change, unlike the equity risk premium", () => {
    company("AAPL", 30, 1.2);
    company("V", 18, 0.9);
    const { show } = open("AAPL");
    fireEvent.change(field(/Equity risk premium/), { target: { value: "6" } });
    show("V");
    expect(values()).toEqual({ tax: "18", beta: "0.9" });
    fireEvent.change(field(/Tax rate/), { target: { value: "10" } });
    fireEvent.change(field(/Beta/), { target: { value: "2" } });
    show("AAPL");
    expect(values()).toEqual({ tax: "30", beta: "1.2" });
    show("V");
    expect(values()).toEqual({ tax: "18", beta: "0.9" });
    expect(field(/Equity risk premium/).value).toBe("6");
  });
  it("go back to a beta of 1.00, as announced, for a stock without beta", () => {
    company("AAPL", 30, 1.8);
    company("NEW", 30, null);
    const { show } = open("AAPL");
    expect(values().beta).toBe("1.8");
    expect(screen.queryByText(/Beta unavailable/)).toBeNull();
    show("NEW");
    expect(values().beta).toBe("1");
    expect(screen.getByText(/Beta unavailable.*1\.00/)).toBeTruthy();
    expect(num(kv("WACC"))).toBeCloseTo(6.595, 1); // half equity at 9.2%, half debt at 3.99%
  });
  it("keep a manual value when the data of the same stock are refreshed, and update the other one", () => {
    company("AAPL", 30, 1.2);
    const { show } = open("AAPL");
    fireEvent.change(field(/Tax rate/), { target: { value: "21" } });
    company("AAPL", 31, 1.4);
    show("AAPL");
    expect(values()).toEqual({ tax: "21", beta: "1.4" });
    fireEvent.change(field(/Beta/), { target: { value: "0.7" } });
    company("AAPL", 32, 1.5);
    show("AAPL");
    expect(values()).toEqual({ tax: "21", beta: "0.7" });
    company("AAPL", null, null);
    show("AAPL");
    expect(values()).toEqual({ tax: "21", beta: "0.7" });
  });
});

describe("Risk-free rate of the WACC tab", () => {
  const daysAgo = (n: number) => new Date(Date.now() - n * 86400_000).toISOString().slice(0, 10);
  const DAY = daysAgo(2);
  const SOURCES: Record<string, string> = { US: "US Treasury (Daily Par Yield Curve Rates)", EA: "ECB Data Portal (YC dataset)", UK: "Bank of England (IADB)" };
  /** Answer of /api/rates/curve/{country}, as the yield curve panel reads it. */
  const curve = (country: string, ...points: [string, number | null][]) => ({
    provenance: { ...prov, source: SOURCES[country] }, errors: [], data: { country, history: points.map(([date, long]) => ({ date, long, short: 1 })) },
  });
  const company = (symbol: string, currency: string | null, priced = currency ?? "USD") => {
    const statements = fin({ debt: 1000 });
    env[`/${symbol}/financials`] = { ...statements, data: { ...statements.data, currency } };
    env[`/${symbol}/profile`] = profile({ shares: 10, beta: 1, currency: priced, fx: { ...EURUSD, from: currency, price_currency: priced, quote_currency: priced, rate: 1 } });
  };
  const at = (symbol: string) => ({ i: "p", type: "valuation", x: 0, y: 0, w: 1, h: 1, config: { symbol } }) as never;
  const open = (symbol: string) => {
    const view = render(<Valuation panel={at(symbol)} />);
    openTab("WACC");
    return { show: (s: string) => view.rerender(<Valuation panel={at(s)} />) };
  };
  const rate = () => field(/Risk-free rate/).value;
  const type = (value: string) => fireEvent.change(field(/Risk-free rate/), { target: { value } });
  const allCurves = () => {
    env["/rates/curve/US"] = curve("US", [DAY, 5.04]);
    env["/rates/curve/EA"] = curve("EA", [DAY, 3.12]);
    env["/rates/curve/UK"] = curve("UK", [DAY, 4.97]);
  };

  it.each([["USD", "5.04", "US Treasury"], ["EUR", "3.12", "ECB"], ["GBP", "4.97", "Bank of England"]])(
    "is the 10-year government rate in %s, with its source and date", (currency, value, source) => {
      allCurves();
      company("X", currency);
      open("X");
      expect(rate()).toBe(value);
      expect(text("rf-source")).toContain(source);
      expect(text("rf-source")).toContain(DAY);
      expect(screen.queryByTestId("rf-default")).toBeNull();
    });
  it("follows the currency of the statements, not that of the price", () => {
    allCurves();
    company("SHEL.L", "USD", "GBP");
    open("SHEL.L");
    expect(rate()).toBe("5.04");
  });
  it("is the one used in the WACC, and in the DCF once sent there", () => {
    env["/rates/curve/US"] = curve("US", [DAY, 5.04]);
    company("X", "USD");
    open("X");
    expect(rate()).toBe("5.04");
    expect(kv("Cost of equity Ke = rf + β·ERP")).toBe("10.04%");
    expect(kv("WACC")).toBe("7.47%"); // half equity at 10.04%, half debt at 6.54% x (1 - 25%)
    fireEvent.click(screen.getByText(/Use this WACC/));
    openTab("DCF");
    expect(field(/^WACC/).value).toBe("7.47");
  });
  it("is the latest one published, with its own date, when the last day has no 10-year point", () => {
    env["/rates/curve/UK"] = curve("UK", [daysAgo(4), 4.9], [daysAgo(3), 4.95], [daysAgo(1), null]);
    company("X", "GBP");
    open("X");
    expect(rate()).toBe("4.95");
    expect(text("rf-source")).toContain(daysAgo(3));
  });
  it("says when the latest rate is old", () => {
    env["/rates/curve/US"] = curve("US", [daysAgo(9), 5.04]);
    company("X", "USD");
    const { show } = open("X");
    expect(text("rf-source")).not.toMatch(/old/i); // the Bank of England publishes about a week late
    env["/rates/curve/US"] = curve("US", [daysAgo(20), 5.04]);
    show("X");
    expect(rate()).toBe("5.04");
    expect(text("rf-source")).toMatch(/old/i);
  });
  it.each([["JPY", /default assumption.*no 10-year.*JPY/i], [null, /default assumption.*currency.*unknown/i]])(
    "stays at 4.2%% with a warning when the currency is %s", (currency, message) => {
      allCurves();
      company("7203.T", currency);
      open("7203.T");
      expect(rate()).toBe("4.2");
      expect(text("rf-default")).toMatch(message);
      expect(screen.queryByTestId("rf-source")).toBeNull();
    });
  it.each([["the source refuses", undefined], ["the curve is empty", curve("EA")], ["it has no 10-year point", curve("EA", [DAY, null])]])(
    "stays at 4.2%% with a warning when %s", (_, answer) => {
      env["/rates/curve/EA"] = answer;
      company("X", "EUR");
      open("X");
      expect(rate()).toBe("4.2");
      expect(kv("WACC")).toBe("6.74%"); // half equity at 9.2%, half debt at 5.7% x (1 - 25%)
      expect(text("rf-default")).toMatch(/default assumption.*euro area.*unavailable/i);
    });
  it("says that the rate is still loading, and never shows the one of the previous currency", () => {
    env.loading = true;
    company("X", "EUR");
    const { show } = open("X");
    expect(rate()).toBe("4.2");
    expect(text("rf-default")).toMatch(/loading/i);
    env["/rates/curve/EA"] = curve("US", [DAY, 5.04]); // what the screen keeps while the new answer is on its way
    show("X");
    expect(rate()).toBe("4.2");
    expect(text("rf-default")).toMatch(/loading/i);
    env["/rates/curve/EA"] = curve("EA", [DAY, 3.12]);
    show("X");
    expect(rate()).toBe("3.12");
    expect(screen.queryByTestId("rf-default")).toBeNull();
  });
  it("keeps a typed rate when the data are refreshed or another tab is opened, and drops it with the stock", () => {
    allCurves();
    company("AAPL", "USD");
    company("SAP.DE", "EUR");
    const { show } = open("AAPL");
    type("3.5");
    expect(kv("Cost of equity Ke = rf + β·ERP")).toBe("8.50%");
    expect(text("rf-source")).toMatch(/by hand.*5\.04%/i); // the source is that of the market rate, not of the typed one
    env["/rates/curve/US"] = curve("US", [DAY, 5.2]);
    company("AAPL", "USD");
    show("AAPL");
    expect(rate()).toBe("3.5");
    delete env["/rates/curve/US"]; // refused this time
    show("AAPL");
    expect(rate()).toBe("3.5");
    openTab("DCF");
    openTab("WACC");
    expect(rate()).toBe("3.5");
    show("SAP.DE");
    expect(rate()).toBe("3.12");
    expect(text("rf-source")).not.toMatch(/by hand/i);
    allCurves();
    show("AAPL");
    expect(rate()).toBe("5.04");
  });
  it("needs no warning once a rate is typed for a currency that is not covered", () => {
    company("7203.T", "JPY");
    open("7203.T");
    type("2");
    expect(screen.queryByTestId("rf-default")).toBeNull();
    type("4.2");
    expect(screen.queryByTestId("rf-default")).toBeNull(); // the user's own choice now
  });
});

describe("Cost of debt of the WACC tab", () => {
  const at = (symbol: string) => ({ i: "p", type: "valuation", x: 0, y: 0, w: 1, h: 1, config: { symbol } }) as never;
  const company = (symbol: string, over: Parameters<typeof fin>[0] = {}, unsuited: string | null = null) => {
    env[`/${symbol}/financials`] = fin({ currency: "USD", debt: 1000, ...over });
    env[`/${symbol}/profile`] = profile({ shares: 10, beta: 1, currency: over.currency ?? "USD", unsuited });
  };
  const market = (rate: number) => { env["/rates/curve/US"] = { provenance: prov, errors: [], data: { country: "US", history: [{ date: "2026-12-24", long: rate, short: 1 }] } }; };
  const open = (symbol: string) => {
    const view = render(<Valuation panel={at(symbol)} />);
    openTab("WACC");
    return { show: (s: string) => view.rerender(<Valuation panel={at(s)} />) };
  };
  const cost = () => field(/Pre-tax cost of debt/).value;
  const type = (label: RegExp, value: string) => fireEvent.change(field(label), { target: { value } });

  it("is the risk-free rate shown plus 1.5 points, and is used in the WACC", () => {
    market(5.04);
    company("X");
    open("X");
    expect(cost()).toBe("6.54");
    expect(kv("WACC")).toBe("7.47%"); // half equity at 10.04%, half debt at 6.54% x (1 - 25%)
  });
  it("also starts from the default risk-free rate when there is no market rate", () => {
    company("7203.T", { currency: "JPY" });
    open("7203.T");
    expect(field(/Risk-free rate/).value).toBe("4.2");
    expect(cost()).toBe("5.7");
  });
  it("follows the risk-free rate when the market or the user changes it", () => {
    market(5.04);
    company("X");
    const { show } = open("X");
    market(4);
    show("X");
    expect(cost()).toBe("5.5");
    type(/Risk-free rate/, "3");
    expect(cost()).toBe("4.5");
    expect(kv("WACC")).toBe("5.69%"); // half equity at 8%, half debt at 4.5% x (1 - 25%)
  });
  it("says that the 1.5 points are an assumption, to be raised for a company in difficulty", () => {
    company("X");
    open("X");
    expect(text("kd-note")).toMatch(/risk-free rate \+ 1\.5 points.*assumption, not company data.*raise.*heavily indebted.*difficulty/i);
  });
  it("keeps a typed value when the data or the risk-free rate change, and drops it with the stock", () => {
    market(5.04);
    company("X");
    company("Y");
    const { show } = open("X");
    type(/Pre-tax cost of debt/, "9");
    expect(kv("WACC")).toBe("8.39%"); // half equity at 10.04%, half debt at 9% x (1 - 25%)
    expect(text("kd-note")).toMatch(/entered by hand.*6\.54%.*risk-free rate \+ 1\.5 points/i);
    market(4);
    company("X");
    show("X");
    type(/Risk-free rate/, "3");
    openTab("DCF");
    openTab("WACC");
    expect(cost()).toBe("9");
    show("Y");
    expect(cost()).toBe("5.5");
    expect(text("kd-note")).not.toMatch(/by hand/i);
    show("X");
    expect(cost()).toBe("5.5");
  });
  it("shows the rate paid by the company, with its year, without using it", () => {
    company("X");
    const { show } = open("X");
    const before = { cost: cost(), wacc: kv("WACC") };
    expect(screen.queryByTestId("kd-paid")).toBeNull();
    company("X", { interest: 46 });
    show("X");
    expect(text("kd-paid")).toMatch(/information.*4\.60%.*2025-12-31.*interest expense.*total debt.*not used/i);
    expect({ cost: cost(), wacc: kv("WACC") }).toEqual(before);
  });
  it.each([["the interest is missing", { interest: null }, null], ["the debt is missing", { interest: 46, debt: null }, null], ["there is no debt", { interest: 46, debt: 0 }, null],
    ["the result makes no sense", { interest: 460 }, null], ["the company is a bank, whose interest is mostly paid on deposits", { interest: 46 }, "Banks"]])(
    "shows no paid rate when %s", (_, over, activity) => {
      company("X", over, activity);
      open("X");
      expect(text("kd-note")).toMatch(/assumption/);
      expect(screen.queryByTestId("kd-paid")).toBeNull();
    });
  it("does not go back to an older year when the last one has no interest", () => {
    company("AAPL");
    const f = env["/AAPL/financials"] as ReturnType<typeof fin>;
    Object.assign(f.data, { periods: ["2024-12-31", P] });
    Object.assign(f.data.statements, { income: { InterestExpense: { "2024-12-31": 46, [P]: null } } });
    Object.assign(f.data.statements.balance, { TotalDebt: { "2024-12-31": 1000, [P]: 1000 } });
    open("AAPL");
    expect(screen.queryByTestId("kd-paid")).toBeNull();
  });
});

describe("Unknown debt", () => {
  const open = (over: Parameters<typeof fin>[0], config = {}) => {
    env["/financials"] = fin(over);
    env["/profile"] = profile({ shares: 10 });
    env["/peers"] = { provenance: prov, errors: [], data: [{ symbol: "Z", pe: 10, pb: 1 }] };
    render(<Valuation panel={{ ...(panel as object), config } as never} />);
  };
  const UNKNOWN = { netDebt: null, debt: null };
  it("is not shown as zero, and the value comes with a warning until the debt is entered", () => {
    open(UNKNOWN);
    expect(field(/Net debt/).value).toBe("");
    expect(kv("− Net debt")).toBe("—");
    const without = num(text("dcf-value"));
    expect(without).toBeGreaterThan(0);
    expect(text("debt-unknown")).toMatch(/debt unknown.*neither debt nor cash.*caution.*Net debt/i);
    fireEvent.change(field(/Net debt/), { target: { value: "0.000001" } }); // in billions: 1,000
    expect(screen.queryByTestId("debt-unknown")).toBeNull();
    expect(num(text("dcf-value"))).toBeCloseTo(without - 1000 / 10, 1);
    fireEvent.change(field(/Net debt/), { target: { value: "" } });
    expect(screen.getByTestId("debt-unknown")).toBeTruthy(); // an emptied field is unknown, not 0
    fireEvent.change(field(/Net debt/), { target: { value: "0" } });
    expect(screen.queryByTestId("debt-unknown")).toBeNull();
  });
  it.each([
    ["net debt and debt are really zero", { netDebt: 0, debt: 0 }],
    ["only the cash is missing and the debt is really zero", { netDebt: null, debt: 0 }],
  ])("gives no warning when %s", (_, over) => {
    open(over);
    expect(screen.queryByTestId("debt-unknown")).toBeNull();
    expect(field(/Net debt/).value).toBe("0");
    openTab("WACC");
    expect(kv("E / (D+E)")).toBe("100.0%");
    expect(screen.queryByTestId("wacc-missing")).toBeNull();
  });
  it("gives no WACC, and does not show the debt as zero there", () => {
    open(UNKNOWN);
    openTab("WACC");
    expect(kv("Debt (book, last FY)")).toMatch(/^—/);
    expect(kv("E / (D+E)")).toBe("—");
    expect(kv("WACC")).toBe("—");
    expect((screen.getByText(/Use this WACC/) as HTMLButtonElement).disabled).toBe(true);
    expect(text("wacc-missing")).toMatch(/debt.*unknown/i);
  });
  it("keeps the warning in the other tabs, whose values stay available", () => {
    open(UNKNOWN);
    const value = num(text("dcf-value"));
    openTab("Sensitivity");
    expect(screen.getByTestId("debt-unknown")).toBeTruthy();
    expect(num(screen.getAllByTestId("sens-cell")[12].textContent)).toBe(value);
    openTab("Comps");
    expect(screen.getByTestId("debt-unknown")).toBeTruthy();
    expect(text("pb-value")).toBe("50.00"); // P/E and P/B do not use the debt
  });
  it("is still marked in a saved scenario", () => {
    const saved = JSON.parse(JSON.stringify({ ...SCENARIO, netDebt: NaN })); // stored as null
    open({}, { scenarios: [{ name: "Blind", symbol: "AAPL", inputs: saved }, { name: "Base", symbol: "AAPL", inputs: SCENARIO }] });
    openTab("Scenarios");
    const [blind, base] = screen.getAllByTestId("scenario-value").map((c) => c.closest("tr")!.textContent);
    expect(blind).toMatch(/debt unknown/i);
    expect(base).not.toMatch(/debt unknown/i);
  });
});

describe("Scenarios of each stock", () => {
  const save = vi.fn();
  const real = useTerminal.getState().setPanelConfig;
  const OLD = { name: "Old", inputs: SCENARIO }, APPLE = { name: "Apple bull", symbol: "AAPL", inputs: SCENARIO }, VISA = { name: "Visa bull", symbol: "V", inputs: SCENARIO };
  const open = (symbol: string, scenarios: object[]) => {
    useTerminal.setState({ setPanelConfig: save });
    env["/financials"] = fin();
    env["/profile"] = profile({ shares: 10 });
    render(<Valuation panel={{ ...(panel as object), config: { symbol, scenarios } } as never} />);
  };
  afterEach(() => { save.mockReset(); vi.restoreAllMocks(); useTerminal.setState({ setPanelConfig: real }); });

  it("are saved with the ticker, next to the existing ones", () => {
    vi.spyOn(window, "prompt").mockReturnValue("Bear");
    open("V", [OLD, APPLE]);
    fireEvent.click(screen.getByText("Save scenario"));
    expect(save).toHaveBeenCalledWith("p", { scenarios: [OLD, APPLE, expect.objectContaining({ name: "Bear", symbol: "V" })] });
  });
  it("cannot be saved while the figures of the previous stock are still on screen", () => {
    env.placeholder = true;
    open("V", []);
    expect((screen.getByText("Save scenario") as HTMLButtonElement).disabled).toBe(true);
  });
  it("are shown only for the open stock, and deleting one keeps all the others", () => {
    open("V", [OLD, APPLE, VISA]);
    openTab("Scenarios");
    expect(screen.queryByText("Apple bull")).toBeNull();
    const row = screen.getByText("Visa bull").closest("tr")!;
    expect(within(row).getByTestId("scenario-upside").textContent).toMatch(/%$/);
    fireEvent.click(within(row).getByTitle("Delete"));
    expect(save).toHaveBeenCalledWith("p", { scenarios: [OLD, APPLE] });
  });
  it("without a ticker are kept apart and never compared with the price", () => {
    open("V", [OLD, VISA]);
    openTab("Scenarios");
    const apart = within(screen.getByTestId("scenarios-unknown"));
    expect(apart.getByText(/action inconnue/i)).toBeTruthy();
    expect(apart.getByText("Old")).toBeTruthy();
    expect(apart.queryByText("Visa bull")).toBeNull();
    expect(num(apart.getByTestId("scenario-value").textContent)).toBeCloseTo(dcf(SCENARIO).perShare, 1);
    expect(apart.getByTestId("scenario-upside").textContent).toBe("—");
    expect(apart.queryByTitle("Load")).toBeNull(); // loading it would compare it with the price of this stock
  });
  it("without a ticker have no separate section when there is none", () => {
    open("V", [VISA]);
    openTab("Scenarios");
    expect(screen.queryByTestId("scenarios-unknown")).toBeNull();
  });
});

describe("Negative value per share", () => {
  const LOSS = { ...SCENARIO, marginStart: -0.2, marginEnd: -0.2 };
  const open = (margin: number, over: Over = {}, currency = "EUR") => {
    env["/financials"] = fin({ margin, currency });
    env["/profile"] = profile({ shares: 10, ...over });
    const scenarios = [{ name: "Loss", symbol: "AAPL", inputs: LOSS }, { name: "Base", symbol: "AAPL", inputs: SCENARIO }];
    render(<Valuation panel={{ ...(panel as object), config: { scenarios } } as never} />);
  };
  it("stays visible with a warning, and is not compared with the price", () => {
    open(-20);
    expect(num(text("dcf-value"))).toBeLessThan(0);
    expect(text("dcf-negative")).toMatch(/negative value.*not a possible price.*losing money/i);
    expect(text("dcf-upside")).toBe("—");
    openTab("Sensitivity");
    expect(screen.getByTestId("dcf-negative")).toBeTruthy();
    const cells = screen.getAllByTestId("sens-cell");
    expect(num(cells[12].textContent)).toBe(num(text("dcf-value")));
    expect(cells.every((c) => num(c.textContent) < 0 && !c.style.background)).toBe(true);
  });
  it("has no gap in the scenarios either, unlike the positive ones", () => {
    open(20);
    openTab("Scenarios");
    const cell = (name: string, id: string) => within(screen.getByText(name).closest("tr")!).getByTestId(id).textContent;
    expect(num(cell("Loss", "scenario-value"))).toBeCloseTo(dcf(LOSS).perShare, 1);
    expect(num(cell("Loss", "scenario-value"))).toBeLessThan(0);
    expect(cell("Loss", "scenario-upside")).toBe("—");
    expect(cell("Base", "scenario-upside")).toMatch(/%$/);
  });
  it("is kept in both currencies, without a gap", () => {
    open(-20, { fx: EURUSD }, "USD");
    expect(num(text("dcf-converted"))).toBeCloseTo(num(text("dcf-value")) * 0.8, 1);
    expect(text("dcf-upside")).toBe("—");
  });
  it("gives no warning when the value is positive, and the warning goes with the assumptions", () => {
    open(20);
    expect(num(text("dcf-value"))).toBeGreaterThan(0);
    expect(screen.queryByTestId("dcf-negative")).toBeNull();
    expect(text("dcf-upside")).toMatch(/%$/);
    openTab("Sensitivity");
    expect(screen.getAllByTestId("sens-cell").every((c) => !!c.style.background)).toBe(true);
    openTab("DCF");
    for (const l of [/EBIT margin Y1/, /EBIT margin Yn/]) fireEvent.change(field(l), { target: { value: "-20" } });
    expect(screen.getByTestId("dcf-negative")).toBeTruthy();
    fireEvent.click(screen.getByText("Reset to seed"));
    expect(screen.queryByTestId("dcf-negative")).toBeNull();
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
