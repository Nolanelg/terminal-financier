import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";

const env: Record<string, unknown> = {};
vi.mock("@/lib/hooks", () => ({
  useEnv: (path: string) => {
    const data = env[path];
    return { data: data && { data, provenance: {}, errors: [] }, isLoading: false, isError: !data, refetch: () => {} };
  },
}));
import Monitor from "./Monitor";
import Briefing from "./Briefing";
import { TickerTape } from "@/components/shell/TickerTape";

const MONITOR = "/api/market/monitor/";
const row = (symbol: string, name: string, pct: number, more = {}) =>
  ({ symbol, name, price: 5, change: 0.05, change_pct: pct, perf: { "1W": pct, "1M": pct, YTD: pct, "1Y": pct }, spark: [], ...more });
const inBp = (b: number, ytd: number | null = b) => ({ change_bp: b, perf_bp: { "1W": b, "1M": b, YTD: ytd, "1Y": b } });
const YIELDS = [ // the 3M moves more in percent of its level, the 30Y more in basis points
  row("^IRX", "US 3M", 1.4, inBp(3.62)), row("^TYX", "US 30Y", 0.9, inBp(4.5, 86.5)), row("^TNX", "US 10Y", 0.0004, inBp(-0.0002, null)),
];
const INDICES = [row("^GSPC", "S&P 500", 0.71)];
const props = (group: string) => ({ panel: { i: "p", type: "monitor", config: { group } } }) as any;
const cells = (name: string) => within(screen.getByText(name).closest("tr")!).getAllByRole("cell");

afterEach(() => { cleanup(); for (const k of Object.keys(env)) delete env[k]; });

describe("Yields move in basis points", () => {
  it("in the UST table, where a missing value never falls back to percent", () => {
    env[MONITOR + "us_yields"] = YIELDS;
    render(<Monitor {...props("us_yields")} />);
    expect(cells("US 30Y").slice(3, 8).map((c) => c.textContent)).toEqual(["+4.5bp", "+5bp", "+5bp", "+87bp", "+5bp"]);
    expect(cells("US 10Y").slice(3, 8).map((c) => c.textContent)).toEqual(["0.0bp", "0bp", "0bp", "—", "0bp"]);
    expect(within(cells("US 10Y")[3]).getByText("0.0bp").className).toContain("flat");
    expect(screen.getByRole("table").textContent).not.toContain("%");
  });

  it.each(["1D", "1W", "1M", "YTD", "1Y"])("sorts %s on the displayed value", (label) => {
    env[MONITOR + "us_yields"] = YIELDS;
    render(<Monitor {...props("us_yields")} />);
    fireEvent.click(screen.getByRole("columnheader", { name: label }));
    expect(screen.getAllByRole("row")[1].textContent).toContain("US 30Y");
  });

  it("while the other tables stay in percent", () => {
    env[MONITOR + "indices"] = INDICES;
    render(<Monitor {...props("indices")} />);
    expect(screen.getByRole("columnheader", { name: "1D%" })).toBeTruthy();
    expect(cells("S&P 500").slice(3, 8).map((c) => c.textContent)).toEqual(["+0.71%", "+0.7%", "+0.7%", "+0.7%", "+0.7%"]);
  });

  it("in the ticker tape", () => {
    env[MONITOR + "us_yields"] = YIELDS;
    env[MONITOR + "indices"] = INDICES;
    render(<TickerTape />);
    expect(screen.getAllByText("UST30Y")[0].closest("button")!.textContent).toContain("+4.5bp");
    expect(screen.getAllByText("SPX")[0].closest("button")!.textContent).toContain("+0.71%");
  });

  it("in the unusual moves of the briefing", () => {
    env["/api/briefing"] = {
      generated_at: "2026-12-24T09:00:00Z", statements: [], sections: {}, disclaimer: "", unusual: [
        { symbol: "^TYX", name: "US 30Y", group: "us_yields", change_pct: 0.9, change_bp: 4.5, zscore: 2.4 },
        { symbol: "BTC-USD", name: "Bitcoin", group: "crypto", change_pct: 4.23, change_bp: null, zscore: 2.1 },
      ],
    };
    render(<Briefing {...props("")} />);
    expect(screen.getByText("US 30Y").parentElement!.textContent).toBe("US 30Y+4.5bp2.4σ");
    expect(screen.getByText("Bitcoin").parentElement!.textContent).toBe("Bitcoin+4.23%2.1σ");
  });
});
