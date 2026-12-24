import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";

const row = (name: string, change: number | null, polarity: number) => ({
  id: name, name, change, polarity, category: "Growth", source: "FRED", unit: "%", frequency: "M", definition: "", latest: null, previous: null,
  stale: false, age_days: 1, points: [], status: "ok",
});
const ROWS = [
  row("GDP up", 0.5, 1), row("GDP down", -0.5, 1), row("Unemployment up", 0.2, -1), row("Unemployment down", -0.2, -1),
  row("Policy rate up", 0.25, 0), row("Policy rate down", -0.25, 0), row("Inflation unchanged", 0, -1), row("No previous value", null, 1),
];
vi.mock("@/lib/hooks", () => ({
  useEnv: () => ({ data: { data: ROWS, provenance: {}, errors: [] }, isLoading: false, isError: false }),
  useApi: () => ({ data: undefined }),
}));
import Macro from "./Macro";

afterEach(cleanup);

it("colours a change by what it means for the economy, not by its sign", () => {
  render(<Macro {...({ panel: { i: "p", type: "macro" } } as any)} />);
  const colour = (name: string) => within(screen.getByText(name).closest("tr")!).getAllByRole("cell")[3].className.replace("num ", "");
  expect(Object.fromEntries(ROWS.map((r) => [r.name, colour(r.name)]))).toEqual({
    "GDP up": "up", "GDP down": "down", "Unemployment up": "down", "Unemployment down": "up",
    "Policy rate up": "flat", "Policy rate down": "flat", "Inflation unchanged": "flat", "No previous value": "flat",
  });
  expect(screen.getByRole("columnheader", { name: "Chg" }).title).toMatch(/green.*good.*red.*bad.*grey/i);
});
