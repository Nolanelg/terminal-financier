import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";

const row = (market: string, category: string, net: number, share: number, x: object = {}) => ({
  id: `${market}|${category}`, market, category, contract: `${market.toUpperCase()} - CME`, unit: "(CONTRACTS OF 100)", date: "2026-12-21", late: false, net, long: 500, short: 100, oi: 2000,
  net_pct_oi: share, change_1w: 50, change_from: "2026-12-14", rank_3y: 62.4, low_3y: { date: "2024-02-06", net: -900 }, high_3y: { date: "2025-07-01", net: 1200 },
  history: [["2026-12-14", net - 50, 1.5], ["2026-12-21", net, share]], ...x,
});
const data = () => ({
  last: "2026-12-21", age_days: 4, missing: [] as string[],
  rows: [row("S&P 500", "Leveraged funds", -374616, -19.84), row("S&P 500", "Asset managers", 901921, 47.79), row("Gold", "Managed money", 105651, 28.52, { rank_3y: null, low_3y: null, high_3y: null, change_1w: null, change_from: null })],
});
const state = vi.hoisted(() => ({ q: null as any, asked: [] as string[], charts: [] as any[], prov: [] as any[] }));
vi.mock("@/lib/hooks", () => ({ useEnv: (p: string) => { state.asked.push(p); return state.q; } }));
vi.mock("@/components/shell/Panel", () => ({ useReportProv: (e: any) => { state.prov.push(e); } }));
vi.mock("@/components/charts/EChart", async (orig) => ({ ...(await orig<object>()), EChart: ({ option }: any) => { state.charts.push(option); return <div data-testid="chart" />; } }));
import Cot from "./Cot";
import { parseCommand } from "@/lib/commands";
import { WIDGETS } from "./registry";
import { PRESETS } from "@/workspace/presets";

const env = (d: object) => ({ data: { data: d, errors: [], provenance: { source: "CFTC" } }, isLoading: false, isError: false });
const open = () => render(<Cot {...({ panel: { i: "p", type: "cot" } } as any)} />);
const cells = () => within(screen.getByRole("table", { name: "Net positions" })).getAllByRole("row").map((r) => within(r).queryAllByRole("cell").map((c) => c.textContent)).filter((r) => r.length > 1);
beforeEach(() => { state.asked = []; state.charts = []; state.prov = []; state.q = env(data()); });
afterEach(cleanup);

describe("COT panel", () => {
  it("gives each category its own line, with net, share, weekly change and place over three years", () => {
    open();
    expect(state.asked[0]).toBe("/api/cot");
    expect(cells()).toEqual([
      ["Leveraged funds", "-374,616", "-19.8%", "+50", "62"],
      ["Asset managers", "+901,921", "+47.8%", "+50", "62"],
      ["Managed money", "+105,651", "+28.5%", "—", "—"],
    ]);
    expect(screen.getAllByText("S&P 500", { selector: "td.group" })).toHaveLength(1);
    expect(state.prov[state.prov.length - 1].provenance.source).toBe("CFTC");
  });
  it("says which day the positions are from, and when they are published", () => {
    open();
    expect(screen.getByTestId("cot-date").textContent).toMatch(/Positions as of Monday 2026-12-21/);
    const note = screen.getByTestId("cot-note").textContent;
    expect(note).toMatch(/Monday.s positions are generally published on Wednesday/);
    expect(note).toMatch(/Wednesday.s on Friday/);
    expect(note).toMatch(/Tuesday.s positions, published on Friday/);
    expect(note).toMatch(/holiday/i);
    expect(note).toMatch(/CFTC/);
    expect(note).toMatch(/0 is the lowest.*three years.*100 the highest/i);
    expect(note).toMatch(/not a buy or sell signal/i);
  });
  it("draws the categories of the chosen market as separate lines, never those of another market", () => {
    open();
    let o = state.charts[state.charts.length - 1];
    expect(o.series.map((s: any) => s.name)).toEqual(["Leveraged funds", "Asset managers"]);
    expect(o.series[0].data).toEqual([["2026-12-14", -374666, 1.5], ["2026-12-21", -374616, -19.84]]);
    const colour = o.series[0].color;
    expect(o.xAxis.axisLine.onZero).toBe(false); // dates stay at the bottom when positions are negative
    expect(o.series[0].markLine.data).toEqual([{ yAxis: 0 }]);
    fireEvent.click(screen.getByText("Managed money"));
    o = state.charts[state.charts.length - 1];
    expect(o.series.map((s: any) => s.name)).toEqual(["Managed money"]);
    expect(o.series[0].color).not.toBe(colour);
    expect(screen.getByTestId("cot-chart-title").textContent).toMatch(/Gold.*net position.*contracts/i);
    expect(screen.getByText(/GOLD - CME/)).toBeTruthy();
  });
  it("explains a missing place or change instead of inventing it", () => {
    open();
    const gold = screen.getByText("Managed money").closest("tr")!;
    expect(gold.querySelector("[title*='three years of comparable reports']")).toBeTruthy();
    expect(gold.querySelector("[title*='No report about a week earlier']")).toBeTruthy();
    const sp = screen.getByText("Leveraged funds").closest("tr")!;
    expect(sp.querySelector("[title*='-900 (2024-02-06)'][title*='+1,200 (2025-07-01)']")).toBeTruthy();
    expect(sp.querySelector("[title*='2026-12-14']")).toBeTruthy();
  });
  it("names the markets that are missing or older than the others", () => {
    const d = data();
    d.missing = ["WTI crude oil"];
    d.rows[2] = row("Gold", "Managed money", 1, 0.1, { late: true, date: "2026-12-08" });
    state.q = env(d);
    open();
    expect(screen.getByRole("status").textContent).toMatch(/WTI crude oil/);
    expect(screen.getByRole("status").textContent).toMatch(/Gold.*2026-12-08/);
  });
  it("does not colour positions as good or bad", () => {
    const { container } = open();
    expect(container.querySelector(".up, .down")).toBeNull();
  });
  it("shows the error of the source and no figure when it is unavailable", () => {
    state.q = { data: undefined, isLoading: false, isError: true, error: { status: 503, detail: { source: "CFTC", message: "HTTP 503" } } };
    open();
    expect(screen.getByRole("alert").textContent).toMatch(/CFTC: HTTP 503/);
    expect(screen.queryByRole("table")).toBeNull();
  });
  it("opens with COT in a workspace of its own, added after the existing ones", () => {
    expect(parseCommand("COT")).toEqual({ kind: "workspace", id: "cot" });
    expect(parseCommand("NEW COT")).toEqual({ kind: "addWidget", type: "cot" });
    expect(WIDGETS.cot.mnemo).toBe("COT");
    expect(PRESETS[PRESETS.length - 1].id).toBe("cot");
    expect(PRESETS.slice(0, -1).some((w) => w.panels.some((p) => p.type === "cot"))).toBe(false);
  });
});
