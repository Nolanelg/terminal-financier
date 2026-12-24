import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";

const ern = (title: string, estimate: number | null, actual: number | null, surprise: number | null) => ({
  type: "earnings", time: "2026-12-17T21:01:00.000Z", symbol: title.slice(0, 4), title, market_cap: 859e9,
  eps_estimate: estimate, eps_actual: actual, surprise_pct: surprise,
});
const EVENTS = [
  ern("Micron", 38.44, 39.93, 3.87), ern("Lennar", 1.43, 0.79, -44.9), ern("In line", 30, 30.01, 0.03), ern("Not published", 1.18, null, null),
  { type: "economic", time: "2026-12-17T13:30:00.000Z", country: "US", title: "Initial Jobless Clm", actual: "189", consensus: null, prior: "203" },
  { type: "economic", time: "2026-12-17T13:30:00.000Z", country: "US", title: "CPI YY", period: "Nov", actual: "2.4", consensus: null, prior: "2.2" },
];
vi.mock("@/lib/hooks", () => ({
  useEnv: () => ({ data: { data: { events: EVENTS }, provenance: {}, errors: [] }, isLoading: false, isError: false }),
}));
import Calendar from "./Calendar";

afterEach(cleanup);

const open = (config = {}) => render(<Calendar {...({ panel: { i: "p", type: "calendar", config } } as any)} />);
/** Text and colour of the cell of a line, by the title of its column. */
const cell = (title: string, column: string) => {
  const at = screen.getAllByRole("columnheader").findIndex((h) => h.textContent === column);
  const td = within(screen.getByText(title).closest("tr")!).getAllByRole("cell")[at];
  return { text: td.textContent, colour: ["up", "down", "flat"].find((c) => td.querySelector(`.${c}`)) };
};

it("shows the surprise of company results in its own column, green above expectations and red below", () => {
  open();
  expect(screen.getAllByRole("columnheader").map((h) => h.textContent).slice(-4)).toEqual(["Actual", "Consensus", "Surprise", "Prior"]);
  expect([cell("Micron", "Actual").text, cell("Micron", "Consensus").text]).toEqual(["39.93", "38.44"]);
  expect(cell("Micron", "Surprise")).toEqual({ text: "+3.9%", colour: "up" });
  expect(cell("Lennar", "Surprise")).toEqual({ text: "-44.9%", colour: "down" });
  expect(cell("In line", "Surprise")).toEqual({ text: "0.0%", colour: "flat" });
  expect(cell("Micron", "Prior").text).toBe("");
});
it("leaves the surprise blank without a percentage and for economic releases", () => {
  open();
  expect(cell("Not published", "Surprise").text).toBe("");
  expect(cell("Initial Jobless Clm", "Surprise").text).toBe("");
  expect(cell("Initial Jobless Clm", "Actual").text).toBe("189");
  expect(cell("Initial Jobless Clm", "Prior").text).toBe("203");
});
it("says that Yahoo gives no consensus for economic releases", () => {
  open();
  expect(screen.getByText(/Yahoo.*no consensus.*economic/i)).toBeTruthy();
});
it("keeps every figure in the small panel: the period moves to the tooltip and long names are cut", () => {
  open({ compact: true });
  expect(screen.getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Time", "Ctry", "Event", "Actual", "Cons.", "Surprise", "Prior"]);
  expect(cell("Micron", "Surprise")).toEqual({ text: "+3.9%", colour: "up" });
  expect(cell("Initial Jobless Clm", "Prior").text).toBe("203");
  const event = screen.getByText("CPI YY").closest("td")!;
  expect(event.title).toBe("CPI YY · Nov");
  expect(event.className).toContain("truncate");
});
