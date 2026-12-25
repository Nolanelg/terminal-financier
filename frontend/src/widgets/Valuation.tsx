import { useEffect, useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { usePanelSymbol, useTerminal } from "@/state/store";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Tabs } from "@/components/ui/Tabs";
import { PriceHistoryNote } from "@/components/ui/SourceBadge";
import { LineSources } from "./LineSources";
import { CostOfDebtNote, DEBT_SPREAD } from "./CostOfDebt";
import { RiskFreeNote, useRiskFree } from "./RiskFree";
import { big, fmt, pct, px, ts, NA } from "@/lib/format";
import { enc } from "@/lib/api";
import { capm, compsValuation, dcf, DCF_UNSUITED, ddmGordon, ddmTwoStage, noDcf, sensitivity, upside, wacc, type DcfInputs } from "@/lib/valuation";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Scenario = { name: string; symbol?: string /* absent from the oldest ones */; inputs: DcfInputs };
type Tab = "dcf" | "wacc" | "sens" | "scen" | "comps" | "ddm";

function NumIn({ label, value, onChange, step = 0.1, suffix = "%", scale = 100, title, dp = 2, blank }: { label: string; value: number; onChange: (v: number) => void; step?: number; suffix?: string; scale?: number; title?: string; dp?: number; blank?: boolean /* an emptied field is missing, not 0 */ }) {
  return (
    <label className="flex items-center gap-1 text-xs" title={title}>
      <span className="w-[118px] text-dim truncate">{label}</span>
      <input className="inp w-[70px] text-right" type="number" step={step} value={Number.isFinite(value) ? +(value * scale).toFixed(dp) : ""}
        onChange={(e) => onChange(blank && e.target.value === "" ? NaN : Number(e.target.value) / scale)} />
      <span className="text-mute text-2xs w-[16px]">{suffix}</span>
    </label>
  );
}

function TaxDefault({ rate }: { rate: number }) {
  return <div className="text-warn text-2xs max-w-[230px]" data-testid="tax-default">
    {pct(rate * 100, 0, false)} is a default assumption, not company data: the tax rate is missing in the latest annual statements.</div>;
}

/** An unknown net debt (empty field, or null once saved) is left out of the calculation, and the screen says so. */
const debtKnown = (i: DcfInputs) => Number.isFinite(i.netDebt);
const calcInputs = (i: DcfInputs): DcfInputs => (debtKnown(i) ? i : { ...i, netDebt: 0 });

export default function Valuation({ panel }: WidgetProps) {
  const [symbol] = usePanelSymbol(panel);
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const [tab, setTab] = useState<Tab>("dcf");
  const prof = useEnv<any>(`/api/equity/${enc(symbol)}/profile`);
  const fin = useEnv<any>(`/api/equity/${enc(symbol)}/financials?freq=annual`);
  const peers = useEnv<any[]>(tab === "comps" ? `/api/equity/${enc(symbol)}/peers` : null);
  useReportProv(fin.data);
  const p = prof.data?.data;
  const f = fin.data?.data;

  // --- defaults derived from the latest fiscal year (transparent: shown as "seed")
  const seed = useMemo(() => {
    if (!f || !f.periods.length) return null;
    const last = f.periods[f.periods.length - 1];
    const r = f.ratios[last] ?? {};
    const inc = f.statements.income, cf = f.statements.cashflow, bal = f.statements.balance;
    const rev = r.revenue ?? NaN;  // never 0: a missing revenue must not look like a result
    const da = inc.ReconciledDepreciation?.[last] ?? cf.DepreciationAndAmortization?.[last] ?? 0;
    const capex = Math.abs(cf.CapitalExpenditure?.[last] ?? 0);
    const growths = f.periods.map((x: string) => f.ratios[x]?.revenue_growth).filter((x: number | null) => x != null) as number[];
    const g0 = growths.length ? growths.slice(-3).reduce((a, b) => a + b, 0) / Math.min(3, growths.length) / 100 : 0.05;
    // without the company profile, the share count comes from the statements (except ADRs: see shares_note)
    const shares = p?.stats?.shares_outstanding ?? (p?.stats?.shares_note ? NaN : r.shares_diluted ?? bal.OrdinarySharesNumber?.[last] ?? NaN);
    const netDebt = r.net_debt ?? ((bal.TotalDebt?.[last] ?? NaN) - (bal.CashCashEquivalentsAndShortTermInvestments?.[last] ?? 0)); // never 0 when the debt is unknown
    const minorities = (bal.TotalEquityGrossMinorityInterest?.[last] ?? 0) - (bal.StockholdersEquity?.[last] ?? 0);
    return {
      last, rev, shares, netDebt, taxMissing: r.effective_tax_rate == null, minorities: Math.max(0, minorities),
      inputs: {
        revenue0: rev, years: 5, growthStart: Math.max(-0.1, Math.min(0.3, g0)), growthEnd: 0.03,
        marginStart: (r.operating_margin ?? NaN) / 100, marginEnd: (r.operating_margin ?? NaN) / 100, // never a default margin
        taxRate: (r.effective_tax_rate ?? 25) / 100, daPct: rev ? da / rev : 0.04, capexPct: rev ? capex / rev : 0.04,
        nwcPct: 0.05, wacc: 0.085, terminalGrowth: 0.025, terminalMethod: "gordon", exitMultiple: p?.valuation?.ev_to_ebitda ?? 12,
        netDebt, minorities: Math.max(0, minorities), shares, midYear: true,
      } as DcfInputs,
    };
  }, [p, f]);

  const [inp, setInp] = useState<DcfInputs | null>(null);
  useEffect(() => { setInp(seed?.inputs ?? null); }, [seed]);
  // WACC builder
  const [erp, setErp] = useState(0.05);
  // Beta, tax rate, risk-free rate and cost of debt are those of the company, unless typed in: a typed value survives
  // new data for the same stock only.
  const [typed, setTyped] = useState<{ beta?: number; tax?: number; rf?: number; kd?: number }>({});
  useEffect(() => setTyped({}), [symbol]);
  const beta = typed.beta ?? (p?.stats?.beta ? Math.round(p.stats.beta * 100) / 100 : 1);
  const tax = typed.tax ?? seed?.inputs.taxRate ?? 0.25;
  const riskFree = useRiskFree(f?.currency);
  const rf = typed.rf ?? riskFree.value;
  const ke = capm(rf, beta, erp);
  const kdDefault = rf + DEBT_SPREAD; // follows the risk-free rate, typed or not
  const kd = typed.kd ?? kdDefault;
  // The DCF stays in the currency of the statements; only the result is converted, to be compared with the price.
  const price = p?.price;
  const fcur = f?.currency, qcur = p?.currency;
  const fx = p?.fx?.from === fcur ? p?.fx : null;
  const sameCcy = price == null || (!!fcur && fcur === qcur);
  const toPrice: number | null = sameCcy ? 1 : fx?.per_share ?? null; // null = not comparable
  /** Gap with the price; none for a negative value, which is not a possible price. */
  const vsPrice = (v: number | null) => (v === null || v < 0 || toPrice === null ? null : upside(v * toPrice, price));
  const mcap: number | null = p?.stats?.market_cap || null;
  const mcapCcy = fx?.quote_currency ?? qcur; // market caps are in pounds even when the price is in pence
  const mcapRate: number | null = !!fcur && fcur === qcur ? 1 : fx?.rate ?? null;
  const equity = mcap !== null && mcapRate !== null ? mcap * mcapRate : NaN; // in the currency of the debt
  const debt = f ? (f.statements.balance.TotalDebt?.[f.periods[f.periods.length - 1]] ?? NaN) : NaN;
  const waccCalc = wacc({ equity, debt, ke, kd, tax });

  const scenarios: Scenario[] = (panel.config?.scenarios as Scenario[]) ?? [];
  const unsuited: string | null = p?.dcf_unsuited ?? null; // activity of a bank or an insurer
  const res = useMemo(() => (inp ? (unsuited ? noDcf(DCF_UNSUITED) : dcf(calcInputs(inp))) : null), [inp, unsuited]);
  const dcfError = res?.error && !(inp!.shares > 0) && p?.stats?.shares_note ? `${res.error} (${p.stats.shares_note})` : res?.error;
  if (prof.isLoading || fin.isLoading) return <Loading label="Loading fundamentals" />;
  if (fin.isError && !fin.data) return <ErrorState error={fin.error} />;
  if (!seed || !inp || !res) return <div className="empty">Valuation needs annual financial statements; none available for {symbol}.</div>;
  const set = (k: keyof DcfInputs) => (v: number) => setInp({ ...inp, [k]: v });
  const fxMissing = `exchange rate between ${fcur ?? "the unknown currency of the statements"} and ${mcapCcy ?? "the unknown currency of the price"} unavailable`;
  /** A value per share: in the price currency first, then as computed in the currency of the statements. */
  const perShare = (v: number | null) => v === null || !Number.isFinite(v) ? px(v) : toPrice === null ? `${px(v)} ${fcur ?? ""}`
    : sameCcy ? px(v) : <>{px(v * toPrice)} {qcur} <span className="text-mute text-2xs">({px(v)} {fcur})</span></>;
  const waccs = [-0.01, -0.005, 0, 0.005, 0.01].map((d) => +(inp.wacc + d).toFixed(4));
  const gs = [-0.01, -0.005, 0, 0.005, 0.01].map((d) => +(inp.terminalGrowth + d).toFixed(4));
  const grid = sensitivity(calcInputs(inp), waccs, gs);
  const dividend: Dividend | null = p?.dividends?.per_share ?? null; // in the unit of the price
  const stale = fin.isPlaceholderData || prof.isPlaceholderData; // still the figures of the previous stock
  const own = scenarios.filter((s) => s.symbol === symbol), unknown = scenarios.filter((s) => !s.symbol);
  /** Without a ticker, neither the currency nor the price to compare with is known. */
  const scenarioTable = (list: Scenario[], known: boolean) => (
    <table className="dt">
      <thead><tr><th className="l">Scenario</th><th>Growth Y1→Yn</th><th>Margin Y1→Yn</th><th>WACC</th><th>g / exit</th><th>EV</th><th>Per share</th><th>vs price</th><th></th></tr></thead>
      <tbody>{list.map((s, i) => {
        const r = dcf(calcInputs(s.inputs));
        const gap = known ? vsPrice(r.perShare) : null;
        return (
          <tr key={i}><td className="l text-amber">{s.name}</td>
            <td>{pct(s.inputs.growthStart * 100, 1, false)} → {pct(s.inputs.growthEnd * 100, 1, false)}</td>
            <td>{pct((s.inputs.marginStart ?? NaN) * 100, 1, false)} → {pct((s.inputs.marginEnd ?? NaN) * 100, 1, false)}</td>
            <td>{pct(s.inputs.wacc * 100, 2, false)}</td>
            <td>{s.inputs.terminalMethod === "gordon" ? pct(s.inputs.terminalGrowth * 100, 2, false) : fmt(s.inputs.exitMultiple, 1) + "x"}</td>
            <td className="num">{big(r.enterpriseValue)}</td><td className="num text-fg" data-testid="scenario-value">{known ? perShare(r.perShare) : px(r.perShare)}{!debtKnown(s.inputs) && <span className="text-warn text-2xs"> debt unknown</span>}</td><td><span data-testid="scenario-upside" className={(gap ?? 0) >= 0 ? "up" : "down"}>{pct(gap)}</span></td>
            <td>{known && <button className="icon-btn" onClick={() => setInp(s.inputs)} title="Load">↺</button>}<button className="icon-btn" onClick={() => setCfg(panel.i, { scenarios: scenarios.filter((x) => x !== s) })} title="Delete">✕</button></td></tr>
        );
      })}</tbody>
    </table>
  );

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center gap-3 px-2 h-[22px] border-b border-line text-xs">
        <span className="sym font-semibold">{symbol}</span><span className="truncate max-w-[200px]">{p?.name}</span>
        <span className="text-mute">Price</span><span className="num">{px(price)} {qcur}</span>
        <span className="text-mute">DCF value</span><span className="num text-amber text-sm" data-testid="dcf-value">{px(res.perShare)}{!sameCcy && Number.isFinite(res.perShare) && ` ${fcur ?? ""}`}</span>
        {!sameCcy && toPrice !== null && Number.isFinite(res.perShare) && <span className="num text-amber text-sm" data-testid="dcf-converted">= {px(res.perShare * toPrice)} {qcur}</span>}
        <span className={`num ${(vsPrice(res.perShare) ?? 0) >= 0 ? "up" : "down"}`} data-testid="dcf-upside">{pct(vsPrice(res.perShare))}</span>
        {!sameCcy && toPrice !== null && <span className="text-mute text-2xs truncate" data-testid="fx-rate" title={`Statements in ${fcur}, price in ${qcur}. Rate: Yahoo Finance ${fx.pair ?? ""}`}>
          {[fx.pair && `1 ${fx.quote_currency} = ${fmt(fx.rate, 4)} ${fcur} (${ts(fx.as_of)})`, fx.quote_currency !== qcur && `1 ${fx.quote_currency} = 100 ${qcur}`].filter(Boolean).join(" · ")}</span>}
      </div>
      {(dcfError || toPrice === null) && <div role="alert" className="px-2 text-xs text-down">
        {dcfError && <div>{dcfError}</div>}
        {toPrice === null && <div>Not compared with the price: {fxMissing}.</div>}
      </div>}
      {!p && <div className="px-2 text-2xs text-warn">Company page unavailable: valuation based on the statements only, no price to compare with.</div>}
      {!unsuited && !debtKnown(inp) && <div className="px-2 text-xs text-warn" data-testid="debt-unknown">
        Debt unknown: missing in the latest annual statements. The value per share counts neither debt nor cash: treat it with caution until you enter Net debt in the DCF tab.</div>}
      {res.perShare < 0 && <div className="px-2 text-xs text-warn" data-testid="dcf-negative">
        Negative value: with these assumptions, the model gives a negative value per share. This is not a possible price; it is common when a company is losing money.</div>}
      <Tabs<Tab> tabs={[{ id: "dcf", label: "DCF" }, { id: "wacc", label: "WACC" }, { id: "sens", label: "Sensitivity" }, { id: "scen", label: "Scenarios" }, { id: "comps", label: "Comps" }, { id: "ddm", label: "DDM" }]} value={tab} onChange={setTab} />
      <div className="flex-1 overflow-auto p-2 text-xs">
        {unsuited && (tab === "dcf" || tab === "sens" || tab === "scen") && <div className="empty" data-testid="dcf-unsuited">
          Activity: {unsuited}. Debt is the raw material of these companies, so free cash flow means little. See the Comps and DDM tabs instead.</div>}
        {tab === "dcf" && !unsuited && (
          <div className="flex gap-3">
            <div className="space-y-0.5 flex-none">
              <div className="section-title">Assumptions</div>
              <NumIn label="Forecast years" value={inp.years} onChange={set("years")} step={1} suffix="y" scale={1} />
              <NumIn label="Revenue growth Y1" value={inp.growthStart} onChange={set("growthStart")} />
              <NumIn label="Revenue growth Yn" value={inp.growthEnd} onChange={set("growthEnd")} />
              <NumIn label="EBIT margin Y1" value={inp.marginStart} onChange={set("marginStart")} blank />
              <NumIn label="EBIT margin Yn" value={inp.marginEnd} onChange={set("marginEnd")} blank />
              <NumIn label="Tax rate" value={inp.taxRate} onChange={set("taxRate")} />
              {seed.taxMissing && inp.taxRate === seed.inputs.taxRate && <TaxDefault rate={inp.taxRate} />}
              <NumIn label="D&A / revenue" value={inp.daPct} onChange={set("daPct")} />
              <NumIn label="Capex / revenue" value={inp.capexPct} onChange={set("capexPct")} />
              <NumIn label="ΔNWC / Δrevenue" value={inp.nwcPct} onChange={set("nwcPct")} title="Working-capital investment as a share of incremental revenue" />
              <NumIn label="WACC" value={inp.wacc} onChange={set("wacc")} step={0.05} />
              <label className="flex items-center gap-1"><span className="w-[118px] text-dim">Terminal value</span>
                <select className="inp" value={inp.terminalMethod} onChange={(e) => setInp({ ...inp, terminalMethod: e.target.value as "gordon" | "exit" })}><option value="gordon">Gordon growth</option><option value="exit">Exit EV/EBITDA</option></select></label>
              {inp.terminalMethod === "gordon" ? <NumIn label="Terminal growth" value={inp.terminalGrowth} onChange={set("terminalGrowth")} step={0.05} /> :
                <NumIn label="Exit EV/EBITDA" value={inp.exitMultiple} onChange={set("exitMultiple")} step={0.5} suffix="x" scale={1} />}
              <label className="flex items-center gap-1"><span className="w-[118px] text-dim">Mid-year discounting</span><input type="checkbox" checked={inp.midYear} onChange={(e) => setInp({ ...inp, midYear: e.target.checked })} /></label>
              <div className="section-title mt-2">Equity bridge ({fcur})</div>
              <NumIn label="Net debt" value={inp.netDebt} onChange={set("netDebt")} step={0.1} suffix="bn" scale={1e-9} dp={3} blank />
              <NumIn label="Minorities" value={inp.minorities} onChange={set("minorities")} step={0.1} suffix="bn" scale={1e-9} dp={3} />
              <NumIn label="Diluted shares" value={inp.shares} onChange={set("shares")} step={1} suffix="m" scale={1e-6} dp={1} />
              <div className="flex gap-1 pt-1">
                <button className="btn" onClick={() => setInp(seed.inputs)}>Reset to seed</button>
                <button className="btn" disabled={stale} onClick={() => { const n = prompt("Scenario name", `Scenario ${own.length + 1}`); if (n) setCfg(panel.i, { scenarios: [...scenarios, { name: n, symbol, inputs: inp }] }); }}>Save scenario</button>
              </div>
              <div className="disclaimer max-w-[230px]">Seed = last FY {seed.last} (revenue {big(seed.rev)}), 3y avg growth, {Number.isFinite(seed.inputs.marginStart) ? "current margin" : "margin missing"}{p?.stats?.shares_date ? `, shares at ${p.stats.shares_date}` : ""}. All editable.</div>
              <div className="max-w-[230px] break-words"><LineSources src={f.line_sources} /></div>
            </div>
            <div className="flex-1 min-w-0 space-y-2">
              <table className="dt">
                <thead><tr><th className="l">{fcur}</th>{res.rows.map((r) => <th key={r.year}>Y{r.year}</th>)}</tr></thead>
                <tbody>
                  {([["Revenue", "revenue"], ["Growth", "growth"], ["EBIT", "ebit"], ["EBIT margin", "margin"], ["NOPAT", "nopat"], ["+ D&A", "da"], ["− Capex", "capex"], ["− ΔNWC", "dNwc"], ["FCFF", "fcff"], ["Discount factor", "discount"], ["PV(FCFF)", "pv"]] as const).map(([l, k]) => (
                    <tr key={k}><td className={`l ${k === "fcff" || k === "pv" ? "text-amber" : ""}`}>{l}</td>{res.rows.map((r) => <td key={r.year} className="num">{k === "growth" || k === "margin" ? pct(r[k] * 100, 1, false) : k === "discount" ? fmt(r[k], 3) : big(r[k])}</td>)}</tr>
                  ))}
                </tbody>
              </table>
              <div className="grid grid-cols-2 gap-x-6">
                <div className="kv">
                  <div>Σ PV(FCFF)</div><div>{big(res.pvFcff)}</div>
                  <div>Terminal value</div><div>{big(res.terminalValue)}</div>
                  <div>PV(terminal value)</div><div>{big(res.pvTerminal)}</div>
                  <div>TV share of EV</div><div className={res.tvShareOfEv > 0.75 ? "text-warn" : ""}>{pct(res.tvShareOfEv * 100, 1, false)}</div>
                  <div>Enterprise value</div><div className="text-fg">{big(res.enterpriseValue)}</div>
                </div>
                <div className="kv">
                  <div>− Net debt</div><div>{big(inp.netDebt)}</div>
                  <div>− Minorities</div><div>{big(inp.minorities)}</div>
                  <div>Equity value</div><div className="text-fg">{big(res.equityValue)}</div>
                  <div>Value per share</div><div className="text-amber">{px(res.perShare)}</div>
                  <div>{inp.terminalMethod === "gordon" ? "Implied exit EV/EBITDA" : "Implied perpetual growth"}</div>
                  <div>{inp.terminalMethod === "gordon" ? (res.impliedExitMultiple ? fmt(res.impliedExitMultiple, 1) + "x" : NA) : pct((res.impliedPerpetualGrowth ?? NaN) * 100, 2, false)}</div>
                </div>
              </div>
              <div className="disclaimer">Model output under YOUR assumptions — an estimate of intrinsic value, not a forecast of the future share price. FCFF = EBIT(1−t) + D&A − Capex − ΔNWC; TV Gordon = FCFF·(1+g)/(WACC−g).</div>
            </div>
          </div>
        )}
        {tab === "wacc" && (
          <div className="max-w-[520px] space-y-1">
            <div className="section-title">Cost of equity (CAPM) & WACC</div>
            <div className="flex flex-wrap items-center gap-x-2">
              <NumIn label="Risk-free rate" value={rf} onChange={(v) => setTyped({ ...typed, rf: v })} title="10-year government rate in the currency of the statements" />
              <RiskFreeNote rf={riskFree} typed={typed.rf !== undefined} />
            </div>
            <NumIn label="Beta" value={beta} onChange={(v) => setTyped({ ...typed, beta: v })} step={0.05} suffix="" scale={1} />
            <NumIn label="Equity risk premium" value={erp} onChange={setErp} />
            <div className="flex flex-wrap items-start gap-x-2">
              <NumIn label="Pre-tax cost of debt" value={kd} onChange={(v) => setTyped({ ...typed, kd: v })} />
              <CostOfDebtNote base={kdDefault} typed={typed.kd !== undefined}
                paid={unsuited ? null /* a bank mostly pays interest on deposits */ : { year: seed.last, interest: f.statements.income.InterestExpense?.[seed.last], debt, currency: fcur }} />
            </div>
            <NumIn label="Tax rate" value={tax} onChange={(v) => setTyped({ ...typed, tax: v })} />
            {seed.taxMissing && tax === seed.inputs.taxRate && <TaxDefault rate={tax} />}
            <div className="kv mt-2">
              <div>Cost of equity Ke = rf + β·ERP</div><div>{pct(ke * 100, 2, false)}</div>
              <div>Equity (market cap)</div><div>{big(mcap)} {mcapCcy}{mcapCcy !== fcur && Number.isFinite(equity) && ` = ${big(equity)} ${fcur}`}</div>
              <div>Debt (book, last FY)</div><div>{big(debt)} {fcur}</div>
              <div>E / (D+E)</div><div>{pct((equity / (equity + debt)) * 100, 1, false)}</div>
              <div className="text-amber">WACC</div><div className="text-amber">{pct(waccCalc * 100, 2, false)}</div>
            </div>
            {!(Number.isFinite(equity) && Number.isFinite(debt)) && <div className="text-warn" data-testid="wacc-missing">WACC not computed: {[!Number.isFinite(equity) && (mcap === null ? "market cap unavailable" : fxMissing),
              !Number.isFinite(debt) && "debt unknown (missing in the latest annual statements)"].filter(Boolean).join("; ")}.</div>}
            <button className="btn btn-go mt-1" onClick={() => setInp({ ...inp, wacc: +waccCalc.toFixed(4) })} disabled={!Number.isFinite(waccCalc) || !!unsuited}>Use this WACC in the DCF</button>
            {!p?.stats?.beta && <div className="text-warn text-2xs">Beta unavailable from Yahoo: 1.00 is a neutral placeholder, enter your own.</div>}
            <div className="disclaimer">Beta from Yahoo (5Y monthly vs local index). Equity at market value, debt at book value (proxy for market value).</div>
          </div>
        )}
        {tab === "sens" && !unsuited && (
          <div>
            <div className="section-title">Value per share{!sameCcy && <span className="normal-case"> in {toPrice === null ? fcur : qcur}</span>} — WACC (rows) × terminal growth (columns)</div>
            <table className="dt w-auto">
              <thead><tr><th className="l">WACC \ g</th>{gs.map((g) => <th key={g}>{pct(g * 100, 2, false)}</th>)}</tr></thead>
              <tbody>{waccs.map((wv, i) => (
                <tr key={wv}><td className="l text-amber">{pct(wv * 100, 2, false)}</td>{grid[i].map((v, j) => {
                  const u = vsPrice(v);
                  return <td key={j} data-testid="sens-cell" className={`num ${i === 2 && j === 2 ? "text-amber font-semibold" : ""}`} style={{ background: u === null ? undefined : u >= 0 ? `rgba(38,214,123,${Math.min(0.35, Math.abs(u) / 150)})` : `rgba(255,77,77,${Math.min(0.35, Math.abs(u) / 150)})` }}>{v === null ? "n/a" : perShare(v)}</td>;
                })}</tr>
              ))}</tbody>
            </table>
            <div className="disclaimer mt-1">Shading = upside/downside vs current price. "n/a" where WACC ≤ g.</div>
          </div>
        )}
        {tab === "scen" && !unsuited && (
          <div>
            {own.length === 0 && <div className="empty">No saved scenario for {symbol}. Tune assumptions in the DCF tab and click "Save scenario" (e.g. Bear / Base / Bull).</div>}
            {own.length > 0 && scenarioTable(own, true)}
            {unknown.length > 0 && <div className="mt-3" data-testid="scenarios-unknown">
              <div className="section-title"><span className="normal-case">Action inconnue</span></div>
              <div className="text-warn">Saved before scenarios kept their ticker: the stock and its currency are unknown, so they are not compared with the price.</div>
              {scenarioTable(unknown, false)}
            </div>}
          </div>
        )}
        {tab === "comps" && (peers.isLoading ? <Loading /> : peers.data ? (() => {
          const others = peers.data.data.filter((x: any) => !x.is_subject);
          const last = f.periods[f.periods.length - 1];
          const eq = f.statements.balance.StockholdersEquity?.[last];
          // Yahoo does not state the currency of its EPS: with two currencies, price / P/E gives it in the price currency,
          // so the P/E method needs no conversion. Book value comes from the statements and does.
          const pe = p?.valuation?.pe_ttm;
          const eps = sameCcy ? p?.fundamentals_ttm?.eps_ttm ?? null : pe > 0 && pe < 200 ? price / pe : null;
          const c = compsValuation({
            eps, bookPerShare: eq && seed.shares ? eq / seed.shares : null,
            ebitda: f.ratios[last]?.ebitda ?? null, netDebt: Number.isFinite(seed.netDebt) ? seed.netDebt : null, shares: seed.shares,
            peerPE: others.map((x: any) => x.pe).filter(Boolean), peerPB: others.map((x: any) => x.pb).filter(Boolean), peerEvEbitda: [],
          });
          return (
            <div className="space-y-2 max-w-[640px]">
              <div className="section-title">Implied value from peer median multiples</div>
              {c.medianPE === null && c.medianPB === null && <div className="text-warn">Peer multiples unavailable: Yahoo refuses the quotes that carry them.</div>}
              <table className="dt w-auto"><thead><tr><th className="l">Method</th><th>Peer median</th><th>Subject metric</th><th>Implied value / share</th><th>vs price</th></tr></thead>
                <tbody>
                  <tr><td className="l">P/E (TTM)</td><td>{fmt(c.medianPE, 1)}x</td><td>EPS {fmt(eps)}{!sameCcy && eps !== null && ` ${qcur}`}</td><td className="num text-fg" data-testid="pe-value">{px(c.byPE)}{!sameCcy && c.byPE !== null && ` ${qcur}`}</td><td data-testid="pe-upside">{c.byPE && toPrice !== null ? pct(upside(c.byPE, price)) : NA}</td></tr>
                  <tr><td className="l">P/B</td><td>{fmt(c.medianPB, 1)}x</td><td>BVPS {fmt(eq && seed.shares ? eq / seed.shares : null)}{!sameCcy && ` ${fcur ?? ""}`}</td><td className="num text-fg" data-testid="pb-value">{perShare(c.byPB)}</td><td data-testid="pb-upside">{pct(vsPrice(c.byPB))}</td></tr>
                  <tr><td className="l">EV/EBITDA (subject: {fmt(p?.valuation?.ev_to_ebitda, 1)}x)</td><td colSpan={4} className="l text-mute">Peer EV/EBITDA not exposed by the free quote feed — use the Screener (EV/EBITDA filter) for sector comps.</td></tr>
                </tbody></table>
              <div className="text-dim">Peers: {others.map((x: any) => x.symbol).join(", ")}</div>
              <div className="disclaimer">Peer multiples in their own currencies; P/E and P/B are currency-neutral ratios but accounting standards may differ. Negative or extreme multiples (&gt;200x) are excluded from the median.</div>
            </div>
          );
        })() : <ErrorState error={peers.error} />)}
        {tab === "ddm" && <Ddm key={symbol} dividend={dividend} price={price} cur={qcur ?? fcur} refused={!p || p.partial} />}
      </div>
      <PriceHistoryNote p={prof.data?.provenance} />
    </div>
  );
}

interface Dividend { amount: number; currency: string; basis: "trailing" | "announced"; published: number; published_currency: string }

function Ddm({ dividend, price, cur, refused }: { dividend: Dividend | null; price: number | null; cur: string; refused: boolean }) {
  const dps = dividend?.amount;
  const [d0, setD0] = useState(dps || NaN); // never a default dividend
  const [r, setR] = useState(0.08);
  const [g, setG] = useState(0.03);
  const [g1, setG1] = useState(0.07);
  const [n, setN] = useState(5);
  const v1 = d0 > 0 ? ddmGordon(d0, r, g) : NaN;
  const v2 = d0 > 0 ? ddmTwoStage(d0, r, g1, n, g) : NaN;
  return (
    <div className="max-w-[520px] space-y-1">
      <div className="section-title">Dividend discount model</div>
      {!(d0 > 0) && <div className="text-warn" role="status">Dividend missing ({refused ? "Yahoo refuses company profiles" : "no dividend reported by the source"}): enter D0 manually to compute the DDM.</div>}
      <NumIn label={`Last annual DPS (D0, ${cur})`} value={d0} onChange={setD0} step={0.01} suffix="" scale={1} blank />
      {dividend && (dividend.basis === "announced" || dividend.published_currency !== dividend.currency) && <div className="text-mute text-2xs" data-testid="d0-origin">
        D0 = {dividend.basis === "announced" ? "announced annual dividend" : "dividends of the last 12 months"} (Yahoo Finance): {fmt(dividend.published)} {dividend.published_currency}
        {dividend.published_currency !== dividend.currency && ` = ${fmt(dividend.amount)} ${dividend.currency}`}</div>}
      <NumIn label="Required return r" value={r} onChange={setR} />
      <NumIn label="Perpetual growth g" value={g} onChange={setG} />
      <NumIn label="Stage-1 growth g1" value={g1} onChange={setG1} />
      <NumIn label="Stage-1 years" value={n} onChange={(v) => setN(Math.max(1, Math.round(v)))} step={1} suffix="y" scale={1} />
      <div className="kv mt-2">
        <div>Gordon: D0(1+g)/(r−g)</div><div className="text-amber">{px(v1)} {Number.isFinite(v1) && price ? `(${pct(upside(v1, price))})` : ""}</div>
        <div>Two-stage DDM</div><div className="text-amber">{px(v2)} {Number.isFinite(v2) && price ? `(${pct(upside(v2, price))})` : ""}</div>
      </div>
      <div className="disclaimer">Undefined when r ≤ g. Suitable for mature dividend payers only.</div>
    </div>
  );
}
