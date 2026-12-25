import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";

const D = 86_400;
const dates = [0, 1, 2, 3].map((i) => 1_798_000_000 + i * D);
const base = {
  dates, series: { "^GSPC": [100, 101, 102, 103], BTC: [100, 90, 95, 99], GLD: [100, 100, 101, 102] },
  stats: Object.fromEntries(["^GSPC", "BTC", "GLD"].map((s) => [s, { name: s, total_return: 1, vol: 10, max_drawdown: -2, sharpe_rf0: 1 }])),
  correlation: { names: [], matrix: [] }, note: "note",
};
const rolling = {
  window: 30, periods: 252, returns: 250, reference: "^GSPC",
  vol: { "^GSPC": [null, null, 12.5, 13.25], BTC: [null, null, 60, 55.5], GLD: [null, null, 15, 14] },
  corr: { BTC: [null, null, 0.4, 0.35], GLD: [null, null, -0.1, -0.25] },
};
const state = vi.hoisted(() => ({ asked: [] as (string | null)[], data: null as unknown, setCfg: null as unknown, charts: [] as any[] }));
vi.mock("@/lib/hooks", () => ({ useEnv: (p: string | null) => { state.asked.push(p); return { data: { data: state.data, errors: [], provenance: {} }, isLoading: false, isError: false }; } }));
vi.mock("@/components/charts/EChart", async (orig) => ({ ...(await orig<object>()), EChart: ({ option }: any) => { state.charts.push(option); return <div data-testid="chart" />; } }));
vi.mock("@/state/store", () => ({ useTerminal: (f: any) => f({ setPanelConfig: state.setCfg }) }));
import Compare from "./Compare";
import { PALETTE } from "@/components/charts/EChart";

const open = (config: object = {}) => render(<Compare {...({ panel: { i: "p", type: "compare", config: { symbols: ["^GSPC", "BTC", "GLD"], ...config } } } as any)} />);
beforeEach(() => { state.asked = []; state.charts = []; state.setCfg = vi.fn(); state.data = { ...base, rolling }; });
afterEach(cleanup);

describe("Rolling view of the Compare panel", () => {
  it("is offered beside the usual view, which stays the default", () => {
    state.data = base;
    open();
    expect(screen.getAllByTestId("chart")).toHaveLength(1);
    expect(state.asked[0]).not.toMatch(/window/);
    fireEvent.click(screen.getByRole("button", { name: "Rolling" }));
    expect(state.setCfg).toHaveBeenCalledWith("p", { view: "rolling" });
  });
  it("asks for 30 sessions by default, 90 on demand", () => {
    open({ view: "rolling" });
    expect(state.asked[0]).toMatch(/window=30/);
    fireEvent.click(screen.getByRole("button", { name: "90 sessions" }));
    expect(state.setCfg).toHaveBeenCalledWith("p", { window: 90 });
    cleanup(); state.asked = [];
    open({ view: "rolling", window: 90 });
    expect(state.asked[0]).toMatch(/window=90/);
  });
  it("draws the volatility of every asset and the correlation of the others with the first", () => {
    open({ view: "rolling" });
    const [vol, corr] = state.charts;
    expect(state.charts).toHaveLength(2);
    expect(vol.series.map((s: any) => s.name)).toEqual(["^GSPC", "BTC", "GLD"]);
    expect(corr.series.map((s: any) => s.name)).toEqual(["BTC", "GLD"]);
    expect([corr.yAxis.min, corr.yAxis.max]).toEqual([-1, 1]);
    expect(screen.getByText(/Rolling volatility.*annualised.*%/i)).toBeTruthy();
    expect(screen.getByText(/Rolling correlation with \^GSPC/i)).toBeTruthy();
  });
  it("keeps the colour of each asset from one chart to the other", () => {
    open({ view: "rolling" });
    const colour = (o: any) => Object.fromEntries(o.series.map((s: any) => [s.name, s.color]));
    const [vol, corr] = state.charts.map(colour);
    expect(vol).toEqual({ "^GSPC": PALETTE[0], BTC: PALETTE[1], GLD: PALETTE[2] });
    expect(corr).toEqual({ BTC: PALETTE[1], GLD: PALETTE[2] });
  });
  it("leaves the sessions before the first complete window empty", () => {
    open({ view: "rolling" });
    expect(state.charts[0].series[0].data).toEqual([[dates[0] * 1000, null], [dates[1] * 1000, null], [dates[2] * 1000, 12.5], [dates[3] * 1000, 13.25]]);
    expect(state.charts[0].series[0].connectNulls).toBeFalsy();
  });
  it("gives the latest values, the common sessions and the date of the last one", () => {
    open({ view: "rolling" });
    const rows = within(screen.getByRole("table", { name: "Latest values" })).getAllByRole("row").map((r) => within(r).queryAllByRole("cell").map((c) => c.textContent));
    expect(rows.slice(1)).toEqual([["^GSPC", "13.3", "1st"], ["BTC", "55.5", "0.35"], ["GLD", "14.0", "-0.25"]]);
    const note = screen.getByTestId("rolling-note").textContent;
    expect(note).toMatch(/4 sessions common to all assets/);
    expect(note).toMatch(/last 2026-12-2\d/);
    expect(note).toMatch(/252 days a year/);
    expect(note).toMatch(/Yahoo Finance/);
  });
  it("draws nothing and says why when the window is not complete", () => {
    const none = [null, null, null, null];
    state.data = { ...base, rolling: { ...rolling, window: 90, returns: 62, vol: { "^GSPC": none, BTC: none, GLD: none }, corr: { BTC: none, GLD: none } } };
    open({ view: "rolling", window: 90, range: "3mo" });
    expect(screen.queryByTestId("chart")).toBeNull();
    expect(screen.getByRole("status").textContent).toMatch(/62 common daily returns.*90 needed.*longer period/i);
  });
  it("says why there is no correlation when the first asset is missing or alone", () => {
    state.data = { ...base, rolling: { ...rolling, reference: null, corr: {} } };
    open({ view: "rolling" });
    expect(state.charts).toHaveLength(1);
    expect(screen.getByRole("status").textContent).toMatch(/\^GSPC.*first of the list.*unavailable/i);
    cleanup(); state.charts = [];
    state.data = { ...base, rolling: { ...rolling, vol: { "^GSPC": rolling.vol["^GSPC"] }, corr: {} } };
    open({ view: "rolling", symbols: ["^GSPC"] });
    expect(state.charts).toHaveLength(1);
    expect(screen.getByRole("status").textContent).toMatch(/add a second asset/i);
  });
});
