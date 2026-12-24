import { act, cleanup, render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({ api: { get: () => new Promise(() => {}) } }));
import { StatusBar } from "./StatusBar";

afterEach(cleanup);

it("reloads the panels when the server has refreshed data, but never the seeds of the DCF", async () => {
  const qc = new QueryClient();
  const health = (refreshed: number) => act(async () => {
    qc.setQueryData(["/api/health"], { status: "ok", cache: { hits: 0, misses: 0, refreshed } });
    await new Promise((r) => setTimeout(r, 5)); // react-query notifies the components in a later tick
  });
  const macro = ["/api/macro/dashboard/US"], series = ["macro", "us_cpi"];
  const profile = ["/api/equity/AAPL/profile"], financials = ["/api/equity/AAPL/financials?freq=annual"];
  for (const key of [macro, series, profile, financials]) qc.setQueryData(key, {});
  const reloaded = (key: string[]) => qc.getQueryState(key)?.isInvalidated;
  render(<QueryClientProvider client={qc}><StatusBar /></QueryClientProvider>);

  await health(3); // first answer: only a starting point
  expect(reloaded(macro)).toBe(false);
  await health(4);
  expect(reloaded(macro)).toBe(true);
  expect(reloaded(series)).toBe(true);
  expect(reloaded(profile)).toBe(false);
  expect(reloaded(financials)).toBe(false);
});
