import { useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { WidgetProps } from "./registry";
import { api } from "@/lib/api";
import { useEnv } from "@/lib/hooks";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Tabs } from "@/components/ui/Tabs";
import { DataTable } from "@/components/ui/DataTable";
import { Pct } from "@/components/ui/Num";
import { PriceHistoryNote } from "@/components/ui/SourceBadge";
import { EChart, AX, TOOLTIP, PALETTE } from "@/components/charts/EChart";
import { big, dirClass, fmt, pct, px, signed, NA } from "@/lib/format";
import { useTerminal } from "@/state/store";
import { ValueAtRisk } from "./PortfolioVar";

/* eslint-disable @typescript-eslint/no-explicit-any */
interface Port { id: number; name: string; base_currency: string; benchmark: string; n_tx: number }
interface Tx { id: number; date: string; symbol: string; type: string; quantity: number; price: number; fees: number; currency: string; note: string | null }
type Tab = "positions" | "allocation" | "performance" | "risk" | "transactions";

export default function Portfolio({ panel }: WidgetProps) {
  const qc = useQueryClient();
  const ports = useQuery({ queryKey: ["ports"], queryFn: () => api.get<Port[]>("/api/portfolios") });
  const pid = (panel.config?.pid as number) ?? ports.data?.[0]?.id;
  const setCfg = useTerminal((s) => s.setPanelConfig);
  const setLink = useTerminal((s) => s.setLink);
  const [tab, setTab] = useState<Tab>("positions");
  const val = useEnv<any>(pid ? `/api/portfolios/${pid}/valuation` : null, { refresh: 120_000 });
  const ana = useEnv<any>(pid && (tab === "performance" || tab === "risk") ? `/api/portfolios/${pid}/analytics` : null);
  const txs = useQuery({ queryKey: ["tx", pid], queryFn: () => api.get<Tx[]>(`/api/portfolios/${pid}/transactions`), enabled: !!pid && tab === "transactions" });
  useReportProv(val.data);
  const refresh = () => { qc.invalidateQueries({ queryKey: [`/api/portfolios/${pid}/valuation`] }); qc.invalidateQueries({ queryKey: [`/api/portfolios/${pid}/analytics`] }); qc.invalidateQueries({ queryKey: [`/api/portfolios/${pid}/var`] }); qc.invalidateQueries({ queryKey: ["tx", pid] }); qc.invalidateQueries({ queryKey: ["ports"] }); };
  const create = useMutation({ mutationFn: (b: { name: string; base_currency: string; benchmark: string }) => api.post<Port>("/api/portfolios", b),
    onSuccess: (p) => { qc.invalidateQueries({ queryKey: ["ports"] }); setCfg(panel.i, { pid: p.id }); } });
  if (ports.isLoading) return <Loading />;
  if (ports.isError) return <ErrorState error={ports.error} />;
  const newPortfolio = () => {
    const name = prompt("Portfolio name", "Main");
    if (!name) return;
    const base = (prompt("Base currency (EUR, USD, GBP, CHF…)", "EUR") || "EUR").toUpperCase();
    const bm = prompt("Benchmark symbol (e.g. URTH = MSCI World ETF, ^GSPC, ^STOXX50E, CW8.PA)", "URTH") || "URTH";
    create.mutate({ name, base_currency: base, benchmark: bm });
  };
  if (!ports.data?.length) {
    return (
      <div className="p-4 text-xs space-y-2 max-w-[560px]">
        <div className="text-amber uppercase font-semibold">No portfolio yet</div>
        <p className="text-dim">Create a portfolio, then add transactions manually or import a CSV (<span className="num">date,symbol,type,quantity,price,fees,currency,note</span>). Data stays in your local SQLite database — no broker or bank connection is needed.</p>
        <button className="btn btn-go" onClick={newPortfolio}>Create portfolio</button>
      </div>
    );
  }
  const v = val.data?.data;
  const s = v?.summary;
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <select className="inp" value={pid} onChange={(e) => setCfg(panel.i, { pid: Number(e.target.value) })}>{ports.data.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.base_currency})</option>)}</select>
        <button className="btn" onClick={newPortfolio}>New</button>
        <TxForm pid={pid!} onDone={refresh} />
        <CsvImport pid={pid!} onDone={refresh} />
        <a className="btn" href={`/api/portfolios/${pid}/export`} download={`portfolio-${pid}.csv`}>Export CSV</a>
        <button className="btn btn-danger" onClick={async () => { if (confirm("Delete this portfolio and all its transactions?")) { await api.del(`/api/portfolios/${pid}`); setCfg(panel.i, { pid: undefined }); qc.invalidateQueries({ queryKey: ["ports"] }); } }}>Delete</button>
      </div>
      {s && (
        <div className="grid grid-cols-4 lg:grid-cols-8 gap-x-3 px-2 py-1 border-b border-line text-xs">
          <Stat l={`Value (${s.base_currency})`} v={big(s.market_value)} />
          <Stat l="Day P&L" v={signed(s.day_pnl, 0)} c={dirClass(s.day_pnl)} />
          <Stat l="Unrealised" v={`${signed(s.unrealized, 0)} (${pct(s.unrealized_pct, 1)})`} c={dirClass(s.unrealized)} />
          <Stat l="Realised" v={signed(s.realized, 0)} c={dirClass(s.realized)} />
          <Stat l="Dividends" v={fmt(s.dividends, 0)} />
          <Stat l="Total P&L" v={signed(s.total_pnl, 0)} c={dirClass(s.total_pnl)} />
          <Stat l="Positions / top wt" v={`${s.n_positions} / ${pct(s.top_weight, 1, false)}`} />
          <Stat l="Cash (implied)" v={s.cash_tracked ? fmt(s.cash, 0) : "not tracked"} t="Cash implied from DEPOSIT/WITHDRAWAL rows and trades. Record DEPOSIT transactions to track cash." />
        </div>
      )}
      <Tabs<Tab> tabs={[{ id: "positions", label: "Positions" }, { id: "allocation", label: "Allocation" }, { id: "performance", label: "Performance" }, { id: "risk", label: "Risk" }, { id: "transactions", label: "Transactions" }]} value={tab} onChange={setTab} />
      <div className="flex-1 overflow-auto min-h-0">
        {val.isLoading ? <Loading label="Valuing portfolio" /> : val.isError && !val.data ? <ErrorState error={val.error} /> : v && (
          <>
            {tab === "positions" && (v.positions.length === 0 ? <div className="empty">No transaction yet — use "+ Transaction" or "Import CSV".</div> :
              <DataTable rows={v.positions.filter((p: any) => p.open)} rowKey={(r: any) => r.symbol} onRow={(r: any) => setLink("A", r.symbol)} cols={[
                { key: "symbol", label: "Ticker", align: "l", render: (r: any) => <span className="sym">{r.symbol}</span> },
                { key: "name", label: "Name", align: "l", render: (r: any) => <span className="inline-block max-w-[150px] truncate align-bottom">{r.name}</span> },
                { key: "quantity", label: "Qty", render: (r: any) => <span className="num">{fmt(r.quantity, r.quantity % 1 ? 4 : 0)}</span> },
                { key: "avg_cost", label: "Avg cost", render: (r: any) => <span className="num">{px(r.avg_cost)}</span> },
                { key: "price", label: "Last", render: (r: any) => <span className="num">{px(r.price)} <span className="text-mute text-2xs">{r.quote_currency}</span></span> },
                { key: "change_pct", label: "1D", render: (r: any) => <Pct v={r.change_pct} /> },
                { key: "market_value_base", label: `Value ${s.base_currency}`, render: (r: any) => <span className="num">{fmt(r.market_value_base, 0)}</span> },
                { key: "weight", label: "Wt", render: (r: any) => <span className="num">{fmt(r.weight, 1)}%</span> },
                { key: "unrealized_base", label: `Unreal. ${s.base_currency}`, render: (r: any) => <span className={`num ${dirClass(r.unrealized_base)}`}>{signed(r.unrealized_base, 0)}</span> },
                { key: "unrealized_pct", label: "Unreal. %", title: "in instrument currency", render: (r: any) => <Pct v={r.unrealized_pct} dp={1} /> },
                { key: "realized", label: "Realised", render: (r: any) => <span className={`num ${dirClass(r.realized)}`}>{signed(r.realized, 0)}</span> },
                { key: "dividends", label: "Divs", render: (r: any) => <span className="num">{fmt(r.dividends, 0)}</span> },
                { key: "asset_class", label: "Class", align: "l", render: (r: any) => <span className="text-dim text-2xs">{r.asset_class}</span> },
              ]} />)}
            {tab === "allocation" && <Allocation alloc={v.allocation} />}
            {tab === "performance" && (ana.isLoading ? <Loading label="Rebuilding history" /> : ana.isError ? <ErrorState error={ana.error} /> : ana.data && <Perf a={ana.data.data} base={s.base_currency} />)}
            {tab === "risk" && v.positions.length > 0 && <ValueAtRisk pid={pid!} />}
            {tab === "risk" && (ana.isLoading ? <Loading label="Computing risk" /> : ana.isError ? <ErrorState error={ana.error} /> : ana.data && <Risk a={ana.data.data} summary={s} />)}
            {tab === "transactions" && (txs.isLoading ? <Loading /> : (
              <table className="dt"><thead><tr><th className="l">Date</th><th className="l">Type</th><th className="l">Symbol</th><th>Qty</th><th>Price / amount</th><th>Fees</th><th className="l">Ccy</th><th className="l">Note</th><th></th></tr></thead>
                <tbody>{(txs.data ?? []).slice().reverse().map((t) => (
                  <tr key={t.id}><td className="l num">{t.date}</td><td className={`l ${t.type === "BUY" ? "up" : t.type === "SELL" ? "down" : "text-info"}`}>{t.type}</td><td className="l sym">{t.symbol}</td><td className="num">{fmt(t.quantity, t.quantity % 1 ? 4 : 0)}</td><td className="num">{px(t.price)}</td><td className="num">{fmt(t.fees)}</td><td className="l">{t.currency}</td><td className="l text-dim">{t.note}</td>
                    <td><button className="icon-btn" onClick={async () => { if (confirm("Delete this transaction?")) { await api.del(`/api/portfolios/${pid}/transactions/${t.id}`); refresh(); } }}>✕</button></td></tr>
                ))}</tbody></table>
            ))}
          </>
        )}
      </div>
      <PriceHistoryNote p={val.data?.provenance} />
      {val.data?.errors?.length ? <div className="px-2 text-2xs text-warn border-t border-line truncate" title={val.data.errors.join("\n")}>⚠ {val.data.errors.join(" · ")}</div> : null}
    </div>
  );
}

function Stat({ l, v, c = "", t }: { l: string; v: string; c?: string; t?: string }) {
  return <div title={t}><div className="lbl">{l}</div><div className={`num text-[12.5px] ${c || "text-fg"}`}>{v}</div></div>;
}

function Allocation({ alloc }: { alloc: Record<string, { name: string; value: number; weight: number }[]> }) {
  const pie = (rows: { name: string; weight: number }[]) => ({
    tooltip: { trigger: "item", backgroundColor: "#0d0f12", borderColor: "#33373f", textStyle: { color: "#e8e6e3", fontSize: 11 }, formatter: "{b}: {c}%" },
    series: [{ type: "pie", radius: ["35%", "68%"], label: { color: "#a3a6ad", fontSize: 10 }, itemStyle: { borderColor: "#000" }, data: rows.map((r, i) => ({ name: r.name, value: +r.weight.toFixed(2), itemStyle: { color: PALETTE[i % PALETTE.length] } })) }],
  });
  const titles: Record<string, string> = { asset_class: "Asset class", sector: "Sector", country: "Country (company HQ)", currency: "Currency" };
  return (
    <div className="grid grid-cols-2 gap-2 p-2">
      {Object.entries(titles).map(([k, t]) => (
        <div key={k} className="border border-line">
          <div className="section-title px-1">{t}</div>
          <div className="h-[170px]"><EChart option={pie(alloc[k] ?? []) as never} /></div>
          <table className="dt"><tbody>{(alloc[k] ?? []).map((r) => <tr key={r.name}><td className="l">{r.name}</td><td className="num">{fmt(r.weight, 1)}%</td><td className="num text-dim">{big(r.value)}</td></tr>)}</tbody></table>
        </div>
      ))}
      <div className="col-span-2 disclaimer">Funds are classified "Diversified (fund)" for sector/country: their look-through exposure is visible in the ETF module.</div>
    </div>
  );
}

function Perf({ a, base }: { a: any; base: string }) {
  const opt = useMemo(() => a.empty ? {} : ({
    tooltip: TOOLTIP, legend: { top: 0, textStyle: { color: "#a3a6ad", fontSize: 10 } },
    grid: [{ left: 50, right: 50, top: 22, height: "55%" }, { left: 50, right: 50, top: "72%", bottom: 20 }],
    xAxis: [{ type: "category", data: a.days, ...AX, gridIndex: 0, axisLabel: { show: false } }, { type: "category", data: a.days, ...AX, gridIndex: 1 }],
    yAxis: [{ type: "value", scale: true, ...AX, gridIndex: 0, name: "index", nameTextStyle: { color: "#6b707a", fontSize: 9 } },
      { type: "value", ...AX, gridIndex: 0, position: "right", splitLine: { show: false }, axisLabel: { ...AX.axisLabel, formatter: (x: number) => big(x, 0) } },
      { type: "value", ...AX, gridIndex: 1, max: 0, name: "DD %", nameTextStyle: { color: "#6b707a", fontSize: 9 } }],
    series: [
      { name: "Portfolio TWR (base 100)", type: "line", showSymbol: false, data: a.index, lineStyle: { width: 1.6, color: "#ff9e1b" }, color: "#ff9e1b" },
      ...(a.benchmark ? [{ name: `Benchmark ${a.benchmark_symbol}`, type: "line", showSymbol: false, data: a.benchmark, lineStyle: { width: 1, color: "#4ea7ff" }, color: "#4ea7ff" }] : []),
      { name: `Value (${base})`, type: "line", yAxisIndex: 1, showSymbol: false, data: a.value, lineStyle: { width: 0.8, color: "#555", type: "dotted" }, color: "#555" },
      { name: "Drawdown", type: "line", xAxisIndex: 1, yAxisIndex: 2, showSymbol: false, data: a.drawdown, areaStyle: { color: "rgba(255,77,77,.25)" }, lineStyle: { width: 0.8, color: "#ff4d4d" }, color: "#ff4d4d" },
    ],
  }), [a, base]);
  if (a.empty) return <div className="empty">Record trades to see performance.</div>;
  return <div className="h-full min-h-[260px] flex flex-col"><div className="flex-1"><EChart option={opt as never} /></div>
    <div className="disclaimer px-2">Time-weighted return (purchases & sales neutralised), dividends included, in {base}. Benchmark: price return converted to {base}.</div></div>;
}

function Risk({ a, summary }: { a: any; summary: any }) {
  const r = a.risk ?? {};
  const corr = a.correlation;
  const hm = useMemo(() => corr?.names?.length ? ({
    tooltip: { position: "top", backgroundColor: "#0d0f12", textStyle: { color: "#e8e6e3", fontSize: 11 } },
    grid: { left: 70, right: 10, top: 10, bottom: 40 },
    xAxis: { type: "category", data: corr.names, ...AX, axisLabel: { ...AX.axisLabel, rotate: 30 } }, yAxis: { type: "category", data: corr.names, ...AX },
    visualMap: { min: -1, max: 1, show: false, inRange: { color: ["#ff4d4d", "#15171b", "#26d67b"] } },
    series: [{ type: "heatmap", data: corr.matrix.flatMap((row: number[], i: number) => row.map((x, j) => [j, i, x])), label: { show: true, color: "#fff", fontSize: 10, formatter: (p: any) => p.data[2].toFixed(2) } }],
  }) : null, [corr]);
  if (a.empty) return <div className="empty">Record trades to see risk metrics.</div>;
  return (
    <div className="grid grid-cols-2 gap-3 p-2 text-xs">
      <div className="kv">
        <div>TWR since inception</div><div className={dirClass(r.twr_total)}>{pct(r.twr_total)}</div>
        <div>Annualised TWR</div><div className={dirClass(r.twr_annualized)}>{pct(r.twr_annualized)}</div>
        <div>Benchmark ({a.benchmark_symbol})</div><div className={dirClass(r.benchmark_total)}>{pct(r.benchmark_total)}</div>
        <div>Volatility (1Y, ann.)</div><div>{pct(r.volatility, 1, false)}</div>
        <div>Max drawdown</div><div className="down">{pct(r.max_drawdown, 1)}</div>
        <div>Sharpe (rf = 0, 1Y)</div><div>{fmt(r.sharpe_rf0)}</div>
        <div>Beta vs benchmark (1Y)</div><div>{fmt(r.beta)}</div>
        <div>Best / worst day</div><div><span className="up">{pct(r.best_day)}</span> / <span className="down">{pct(r.worst_day)}</span></div>
        <div>Concentration (HHI)</div><div title="Herfindahl index: 1/N for equal weights, 1 for a single position">{fmt(summary.hhi, 3)} <span className="text-mute">(eff. N {summary.hhi ? fmt(1 / summary.hhi, 1) : NA})</span></div>
        <div>Largest position</div><div>{pct(summary.top_weight, 1, false)}</div>
      </div>
      <div>
        <div className="section-title">Contribution to P&L</div>
        <table className="dt"><tbody>{(a.contribution ?? []).map((c: any) => (
          <tr key={c.symbol}><td className="l sym">{c.symbol}</td><td className={`num ${dirClass(c.pnl)}`}>{signed(c.pnl, 0)}</td><td className="num text-dim">{c.share == null ? NA : `${fmt(c.share, 0)}%`}</td></tr>
        ))}</tbody></table>
      </div>
      <div className="col-span-2">
        <div className="section-title">Correlation of daily returns (1Y, current holdings)</div>
        {hm ? <div className="h-[220px]"><EChart option={hm as never} /></div> : <div className="text-mute">Needs at least two positions with price history.</div>}
      </div>
    </div>
  );
}

function TxForm({ pid, onDone }: { pid: number; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), type: "BUY", symbol: "", quantity: "", price: "", fees: "0", currency: "EUR", note: "" });
  const [err, setErr] = useState("");
  const submit = async () => {
    try {
      setErr("");
      await api.post(`/api/portfolios/${pid}/transactions`, { ...f, symbol: f.symbol.toUpperCase(), quantity: Number(f.quantity || 0), price: Number(f.price || 0), fees: Number(f.fees || 0) });
      setOpen(false); onDone();
    } catch (e) { setErr((e as Error).message); }
  };
  if (!open) return <button className="btn btn-go" onClick={() => setOpen(true)}>+ Transaction</button>;
  const inp = (k: keyof typeof f, w: number, ph: string, type = "text") => <input className="inp" style={{ width: w }} type={type} placeholder={ph} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} aria-label={ph} />;
  return (
    <div className="flex items-center gap-1 flex-wrap border border-amber/50 px-1">
      {inp("date", 112, "date", "date")}
      <select className="inp" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{["BUY", "SELL", "DIVIDEND", "DEPOSIT", "WITHDRAWAL", "FEE"].map((t) => <option key={t}>{t}</option>)}</select>
      {inp("symbol", 80, "symbol")}{inp("quantity", 70, "qty", "number")}{inp("price", 80, f.type === "BUY" || f.type === "SELL" ? "price" : "amount", "number")}{inp("fees", 50, "fees", "number")}
      <select className="inp" value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })}>{["EUR", "USD", "GBP", "CHF", "JPY", "CAD", "SEK", "DKK", "HKD"].map((c) => <option key={c}>{c}</option>)}</select>
      {inp("note", 90, "note")}
      <button className="btn btn-go" onClick={submit}>Add</button><button className="btn" onClick={() => setOpen(false)}>✕</button>
      {err && <span className="text-down text-2xs">{err}</span>}
      <span className="text-2xs text-mute">Price in the instrument's trading currency (e.g. GBP for .L in pounds, not pence).</span>
    </div>
  );
}

function CsvImport({ pid, onDone }: { pid: number; onDone: () => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const [msg, setMsg] = useState<string>("");
  return (
    <>
      <input ref={ref} type="file" accept=".csv,text/csv" className="hidden" onChange={async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const fd = new FormData();
        fd.append("file", file);
        try {
          const r = await api.post<{ parsed: number; inserted: number; errors: string[] }>(`/api/portfolios/${pid}/import`, fd);
          setMsg(r.errors.length ? `✕ ${r.errors.length} error(s): ${r.errors.slice(0, 3).join("; ")}` : `✓ ${r.inserted} transactions imported`);
          if (r.inserted) onDone();
        } catch (er) { setMsg(`✕ ${(er as Error).message}`); }
        e.target.value = "";
      }} />
      <button className="btn" onClick={() => ref.current?.click()} title="CSV columns: date,symbol,type,quantity,price,fees,currency,note (type = BUY/SELL/DIVIDEND/DEPOSIT/WITHDRAWAL/FEE)">Import CSV</button>
      {msg && <span className={`text-2xs ${msg.startsWith("✓") ? "text-up" : "text-down"} max-w-[300px] truncate`} title={msg}>{msg}</span>}
    </>
  );
}
