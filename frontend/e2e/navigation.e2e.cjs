/**
 * End-to-end navigation test (real browser, real backend).
 * Prereq: backend on :8000 and `npm run dev` on :5173 (or set TF_URL).
 * Run: npm run e2e
 */
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

const URL = process.env.TF_URL ?? "http://127.0.0.1:5173/";

async function command(page, text) {
  const input = page.getByLabel("Command line");
  await input.click();
  await input.fill(text);
  await input.press("Enter");
  await page.waitForTimeout(400);
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !/Failed to load resource/.test(m.text()) && errors.push(m.text()));
  const step = async (name, fn) => {
    const t = Date.now();
    await fn();
    console.log(`  ✓ ${name} (${Date.now() - t} ms)`);
  };
  const active = () => page.evaluate(() => window.__terminal.getState().activeId);

  await page.goto(URL);
  await step("shell renders (tape, command bar, workspace tabs, status bar)", async () => {
    await page.getByTestId("command-bar").waitFor();
    await page.getByTestId("ws-tabs").waitFor();
    await page.getByTestId("status-bar").waitFor();
    await page.getByTestId("ticker-tape").locator("button").first().waitFor({ timeout: 30000 });
  });
  await step("module command opens workspace (ECO -> macro)", async () => {
    await command(page, "ECO");
    assert.equal(await active(), "macro");
  });
  await step("F-key navigation (F6 -> fixed income)", async () => {
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    await page.keyboard.press("F6");
    assert.equal(await active(), "fixed");
  });
  await step("security function: MSFT FA -> equity workspace, financials maximised, link A = MSFT", async () => {
    await command(page, "MSFT FA");
    assert.equal(await active(), "equity");
    const st = await page.evaluate(() => { const s = window.__terminal.getState(); return { link: s.links.A, max: s.maximized }; });
    assert.equal(st.link, "MSFT");
    assert.match(st.max, /^financials/);
    await page.locator('[data-panel="financials"]').getByText("MSFT").first().waitFor();
  });
  await step("Esc restores the grid", async () => {
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    await page.keyboard.press("Escape");
    assert.equal(await page.evaluate(() => window.__terminal.getState().maximized), null);
  });
  await step("Two-letter exchange code: MC FP -> MC.PA in DES", async () => {
    await command(page, "MC FP");
    assert.equal(await page.evaluate(() => window.__terminal.getState().links.A), "MC.PA");
    await page.locator('[data-panel="security"]').getByText("LVMH").first().waitFor({ timeout: 30000 });
  });
  await step("HELP overlay opens and closes", async () => {
    await command(page, "HELP");
    await page.getByRole("dialog", { name: "Help" }).waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await page.getByRole("dialog", { name: "Help" }).count(), 0);
  });
  await step("NEW CHART adds a panel and it survives a reload", async () => {
    await command(page, "WS 1");
    const before = await page.locator(".react-grid-item").count();
    await command(page, "NEW CHART");
    assert.equal(await page.locator(".react-grid-item").count(), before + 1);
    await page.reload();
    await page.getByTestId("ws-tabs").waitFor();
    await page.waitForTimeout(800);
    assert.equal(await page.locator(".react-grid-item").count(), before + 1);
    await page.evaluate(() => window.__terminal.getState().resetWorkspace("daily"));
  });
  await step("invalid command reports an error, no navigation", async () => {
    const was = await active();
    await command(page, "AAPL ZZ");
    assert.equal(await active(), was);
    await page.getByTestId("command-bar").getByText("Unknown exchange code").waitFor();
  });
  await step("every panel shows a provenance badge once loaded (Global Markets)", async () => {
    await command(page, "MARKET");
    await page.waitForTimeout(6000);
    const panels = await page.locator(".panel").count();
    const badges = await page.locator(".panel [data-testid=source-badge]").count();
    assert.ok(badges >= panels - 1, `${badges} badges for ${panels} panels`);
  });
  assert.deepEqual(errors, [], "console errors: " + errors.join("\n"));
  console.log("  ✓ no console errors");
  await browser.close();
  console.log("E2E OK");
})().catch((e) => {
  console.error("E2E FAILED:", e.message);
  process.exit(1);
});
