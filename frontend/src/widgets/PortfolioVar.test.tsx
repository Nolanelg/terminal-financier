import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";

const OK = {
  portfolio_id: 7, available: true, reason: null, base_currency: "EUR", value: 40_000, returns: 499, first: "2024-12-27", last: "2026-12-23", left_out: [] as object[],
  levels: [{ level: 95, var_pct: 1.875, var_amount: 750, beyond_pct: 2.9, beyond_amount: 1160, days_beyond: 24 }, { level: 99, var_pct: 3.5, var_amount: 1400, beyond_pct: 4.25, beyond_amount: 1700, days_beyond: 4 }],
};
const state = vi.hoisted(() => ({ q: null as unknown, asked: [] as (string | null)[] }));
vi.mock("@/lib/hooks", () => ({ useEnv: (p: string | null) => { state.asked.push(p); return state.q; } }));
import { ValueAtRisk } from "./PortfolioVar";

const answer = (data: object) => { state.q = { data: { data, errors: [], provenance: {} }, isLoading: false, isError: false }; };
const open = () => render(<ValueAtRisk pid={7} />);
beforeEach(() => { state.asked = []; answer(OK); });
afterEach(cleanup);

describe("Possible 1-day loss of the portfolio", () => {
  it("shows both levels in money and in percent, with the average loss beyond", () => {
    open();
    expect(state.asked[0]).toBe("/api/portfolios/7/var");
    const rows = within(screen.getByRole("table", { name: "Value at risk" })).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));
    expect(rows).toEqual([["95% (1 day in 20)", "750 EUR", "1.88%", "1,160 EUR", "2.90%", "24 of 499"], ["99% (1 day in 100)", "1,400 EUR", "3.50%", "1,700 EUR", "4.25%", "4 of 499"]]);
  });
  it("says that it is not the maximum loss", () => {
    open();
    expect(screen.getByTestId("var-warning").textContent).toMatch(/not the maximum loss.*24 sessions out of 499.*worse than any/i);
  });
  it("gives the sessions, their dates, the method and the source", () => {
    open();
    const t = screen.getByTestId("var-note").textContent;
    expect(t).toMatch(/499 daily returns, 2024-12-27 to 2026-12-23/);
    expect(t).toMatch(/current weights.*converted to EUR/i);
    expect(t).toMatch(/cash is not included/i);
    expect(t).toMatch(/Source: Yahoo Finance/);
  });
  it("shows no figure and says why when it cannot be computed", () => {
    answer({ ...OK, available: false, levels: [], reason: "NEW (100.0%): only 200 sessions of history, 251 needed." });
    open();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByTestId("var-warning")).toBeNull();
    expect(screen.getByRole("status").textContent).toMatch(/Not computed.*NEW \(100\.0%\).*200 sessions/);
  });
  it("names the small positions left out", () => {
    answer({ ...OK, left_out: [{ symbol: "ZZZ", weight: 3, reason: "no price history" }] });
    open();
    expect(screen.getByTestId("var-left-out").textContent).toMatch(/ZZZ \(3\.0%\): no price history/);
  });
  it("never shows the figure of another portfolio while the right one loads", () => {
    answer({ ...OK, portfolio_id: 3 });
    open();
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("shows the error of the server", () => {
    state.q = { data: undefined, isLoading: false, isError: true, error: new Error("boom") };
    open();
    expect(screen.getByText(/boom/)).toBeTruthy();
  });
});
