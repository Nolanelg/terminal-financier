import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";

const quote = (symbol: string, name: string, group: string, price: number, extra = {}) => ({ symbol, name, group, price, change_pct: 1, market_time: 1_798_190_000, ...extra });
const SNAP = {
  day: "2026-12-25", taken_at: "2026-12-25T09:31:12+01:00",
  headline: { tone: "up", title: "Markets broadly higher", detail: "20 of 23 indices up" },
  statements: [{ kind: "fact", text: "S&P 500: +1.00% in the latest session." }],
  key: ["^GSPC", "^TNX", "^VIX"],
  unusual: [{ symbol: "HG=F", name: "Copper", group: "commodities", change_pct: -4, zscore: -3.1 }],
  prices: [quote("^GSPC", "S&P 500", "indices", 6000), quote("^TNX", "US 10Y Treasury", "us_yields", 4.1, { unit: "%", change_bp: 3 }),
    quote("^VIX", "CBOE Volatility Index", "indices", 15), quote("HG=F", "Copper", "commodities", 5, { unit: "USD / lb", change_pct: -4 })],
  macro: { US: [{ id: "US.cpi_yoy", name: "CPI YoY", category: "Inflation", source: "FRED", unit: "%", frequency: "M", polarity: -1, date: "2026-11-01", value: 2.5, previous: 2, change: 0.5, stale: false }], EA: [], FR: [] },
  events: [{ type: "central_bank", time: "2026-12-26T00:00:00Z", all_day: true, country: "US", title: "FOMC meeting", url: "https://www.federalreserve.gov/x" },
    { type: "economic", time: "2026-12-26T13:30:00Z", country: "US", title: "CPI YY, NSA" }],
  news: [{ title: "Fed holds rates", url: "https://example.org/fed", source: "CNBC", published: 1_798_190_000 }, { title: "Odd link", url: "javascript:alert(1)", source: "X" }],
  missing: ["Macro FR: no figure"],
};
const DAYS = {
  days: [{ day: "2026-12-26", state: "waiting" }, { day: "2026-12-25", state: "saved", taken_at: SNAP.taken_at, missing: 1 }, { day: "2026-12-24", state: "missed" },
    { day: "2026-12-23", state: "saved", taken_at: "2026-12-23T08:00:00+01:00", missing: 0 }],
  problem: null as string | null, next_try: null as string | null,
};
const SINCE = {
  "^GSPC": { price: 6060, market_time: 1_798_200_000, change_pct: 1, change_bp: null }, "^TNX": { price: 4, market_time: 1_798_200_000, change_pct: null, change_bp: -10 },
  "HG=F": { price: 4.9, market_time: 1_798_200_000, change_pct: -2, change_bp: null },
};
const state = vi.hoisted(() => ({ overview: null as unknown, since: null as unknown, asked: [] as (string | null)[] }));
vi.mock("@/lib/hooks", () => ({
  // like the real hook, the previous answer stays there while the next one loads, and when nothing is asked
  useApi: (path: string | null) => ({ data: path === "/api/history" ? state.overview : SNAP, isLoading: false, isError: false }),
  useEnv: (path: string | null) => { state.asked.push(path); return state.since; },
}));
import History from "./History";
import { parseCommand } from "@/lib/commands";
import { PRESETS } from "@/workspace/presets";
import { WIDGETS } from "./registry";

const open = () => render(<History {...({ panel: { i: "p", type: "history" } } as any)} />);
/** Cells of the line of an instrument, by the title of their column. */
const line = (section: string, name: string) => {
  const table = screen.getByRole("table", { name: section });
  const heads = within(table).getAllByRole("columnheader").map((h) => h.textContent);
  const cells = within(within(table).getByText(name).closest("tr")!).getAllByRole("cell");
  return Object.fromEntries(heads.map((h, i) => [h, cells[i].textContent]));
};

beforeEach(() => {
  state.overview = DAYS;
  state.since = { data: { data: SINCE, provenance: {}, errors: [] }, isError: false };
});
afterEach(cleanup);

it("opens the latest snapshot with its exact time, its briefing and what it lacks", () => {
  open();
  expect(screen.getByText(/2026-12-25 09:31:12/).textContent).toContain("UTC+01:00");
  expect(screen.getByText("Markets broadly higher")).toBeTruthy();
  expect(screen.getByText("S&P 500: +1.00% in the latest session.")).toBeTruthy();
  expect(screen.getByText(/Macro FR: no figure/)).toBeTruthy();
});

it("compares the price of the snapshot with the current one, in basis points for yields", () => {
  open();
  expect(line("Key figures", "S&P 500")).toMatchObject({ Snapshot: "6,000.00", Now: "6,060.00", Since: "+1.00%" });
  expect(line("Key figures", "US 10Y Treasury")).toMatchObject({ Snapshot: "4.1000", Now: "4.0000", Since: "-10.0bp" });
  expect(line("Unusual moves", "Copper")).toMatchObject({ "That day": "-4.00%", Z: "-3.1σ", Snapshot: "5.0000", Now: "4.9000", Since: "-2.00%" });
});

it("leaves the current price blank when Yahoo does not give it, without hiding the snapshot", () => {
  open();
  expect(line("Key figures", "CBOE Volatility Index")).toMatchObject({ Snapshot: "15.00", Now: "—", Since: "—" });
  cleanup();
  state.since = { data: undefined, isError: true };
  open();
  expect(line("Key figures", "S&P 500")).toMatchObject({ Snapshot: "6,000.00", Now: "—", Since: "—" });
  expect(screen.getByText(/current prices are unavailable/i)).toBeTruthy();
});

it("shows missed days and never fills them", () => {
  open();
  const missed = screen.getByRole("button", { name: /2026-12-24.*missed/i });
  expect(missed.className).toContain("text-down");
  expect(screen.getByRole("button", { name: /2026-12-23.*saved/i }).className).not.toContain("text-down");
  fireEvent.click(missed);
  expect(screen.getByText(/no snapshot on 2026-12-24/i)).toBeTruthy();
  expect(screen.queryByText("Markets broadly higher")).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
  expect(state.asked[state.asked.length - 1]).toBeNull();
});

it("says why the snapshot of the day is waiting", () => {
  state.overview = { ...DAYS, days: [DAYS.days[0]], problem: "[yahoo] HTTP 429", next_try: "2026-12-26T09:15:00+01:00" };
  open();
  expect(screen.getByText(/HTTP 429/).textContent).toMatch(/next try at 09:15/i);
});

it("keeps the links of events and headlines, only when they are web addresses", () => {
  open();
  expect(screen.getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual(["https://www.federalreserve.gov/x", "https://example.org/fed"]);
  expect(screen.getByText("CPI YY, NSA")).toBeTruthy();
  expect(screen.getByText("Odd link")).toBeTruthy();
});

it("shows the macro figures of that day with their period", () => {
  open();
  fireEvent.click(screen.getByRole("button", { name: "Macro" }));
  expect(line("Macro figures", "CPI YoY")).toMatchObject({ Value: "2.50", Prior: "2.00", Period: "2026-11" });
});

it("opens with HIST in a workspace of its own, added after the existing ones", () => {
  expect(parseCommand("HIST")).toEqual({ kind: "workspace", id: "history" });
  expect(parseCommand("NEW HIST")).toEqual({ kind: "addWidget", type: "history" });
  expect(WIDGETS.history.mnemo).toBe("HIST");
  const at = PRESETS.findIndex((w) => w.id === "history");
  expect(at).toBeGreaterThan(0);
  expect(PRESETS.slice(0, at).some((w) => w.panels.some((p) => p.type === "history"))).toBe(false);
});
