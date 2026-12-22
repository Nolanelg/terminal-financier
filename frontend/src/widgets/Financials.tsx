import { useMemo, useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { usePanelSymbol } from "@/state/store";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { Seg, Tabs } from "@/components/ui/Tabs";
import { big, fmt, pct, NA } from "@/lib/format";
import { enc } from "@/lib/api";
import { LineSources } from "./LineSources";
import { EChart, AX, TOOLTIP } from "@/components/charts/EChart";

interface Fund {
  symbol: string; frequency: string; currency: string; periods: string[];
  statements: Record<"income" | "balance" | "cashflow", Record<string, Record<string, number>>>;
  ratios: Record<string, Record<string, number | null>>;
  line_sources?: Record<string, string>;
}
interface SecFacts { lines: Record<string, Record<string, number>>; concepts: Record<string, string>; name: string; cik: number }

const LABELS: Record<string, string> = {
  TotalRevenue: "Revenue", CostOfRevenue: "Cost of revenue", GrossProfit: "Gross profit", ResearchAndDevelopment: "R&D",
  SellingGeneralAndAdministration: "SG&A", OperatingExpense: "Operating expenses", OperatingIncome: "Operating income",
  EBITDA: "EBITDA", NormalizedEBITDA: "Normalized EBITDA", EBIT: "EBIT", InterestExpense: "Interest expense", PretaxIncome: "Pre-tax income",
  TaxProvision: "Tax provision", NetIncome: "Net income", NetIncomeCommonStockholders: "Net income to common", DilutedEPS: "EPS diluted",
  BasicEPS: "EPS basic", DilutedAverageShares: "Diluted shares", ReconciledDepreciation: "D&A",
  TotalAssets: "Total assets", CurrentAssets: "Current assets", CashAndCashEquivalents: "Cash & equivalents",
  CashCashEquivalentsAndShortTermInvestments: "Cash + ST investments", Receivables: "Receivables", Inventory: "Inventory", NetPPE: "Net PP&E",
  Goodwill: "Goodwill", OtherIntangibleAssets: "Other intangibles", TotalLiabilitiesNetMinorityInterest: "Total liabilities",
  CurrentLiabilities: "Current liabilities", AccountsPayable: "Accounts payable", TotalDebt: "Total debt", LongTermDebt: "Long-term debt",
  CurrentDebt: "Current debt", NetDebt: "Net debt", StockholdersEquity: "Shareholders' equity", TotalEquityGrossMinorityInterest: "Total equity incl. minorities",
  WorkingCapital: "Working capital", InvestedCapital: "Invested capital", TangibleBookValue: "Tangible book value", OrdinarySharesNumber: "Shares outstanding",
  OperatingCashFlow: "Operating cash flow", CapitalExpenditure: "Capex", FreeCashFlow: "Free cash flow", DepreciationAndAmortization: "D&A",
  ChangeInWorkingCapital: "Change in working capital", StockBasedCompensation: "Stock-based comp.", InvestingCashFlow: "Investing cash flow",
  FinancingCashFlow: "Financing cash flow", CashDividendsPaid: "Dividends paid", RepurchaseOfCapitalStock: "Buybacks", IssuanceOfDebt: "Debt issued",
  RepaymentOfDebt: "Debt repaid", EndCashPosition: "End cash",
};
const ORDER: Record<string, string[]> = {
  income: ["TotalRevenue", "CostOfRevenue", "GrossProfit", "ResearchAndDevelopment", "SellingGeneralAndAdministration", "OperatingExpense", "OperatingIncome", "EBITDA", "EBIT", "InterestExpense", "PretaxIncome", "TaxProvision", "NetIncome", "NetIncomeCommonStockholders", "DilutedEPS", "BasicEPS", "DilutedAverageShares", "ReconciledDepreciation", "NormalizedEBITDA"],
  balance: ["TotalAssets", "CurrentAssets", "CashAndCashEquivalents", "CashCashEquivalentsAndShortTermInvestments", "Receivables", "Inventory", "NetPPE", "Goodwill", "OtherIntangibleAssets", "TotalLiabilitiesNetMinorityInterest", "CurrentLiabilities", "AccountsPayable", "TotalDebt", "LongTermDebt", "CurrentDebt", "NetDebt", "StockholdersEquity", "TotalEquityGrossMinorityInterest", "WorkingCapital", "InvestedCapital", "TangibleBookValue", "OrdinarySharesNumber"],
  cashflow: ["OperatingCashFlow", "CapitalExpenditure", "FreeCashFlow", "DepreciationAndAmortization", "ChangeInWorkingCapital", "StockBasedCompensation", "InvestingCashFlow", "FinancingCashFlow", "CashDividendsPaid", "RepurchaseOfCapitalStock", "IssuanceOfDebt", "RepaymentOfDebt", "EndCashPosition"],
};
const RATIOS: [string, string, "pct" | "x" | "big" | "n"][] = [
  ["revenue", "Revenue", "big"], ["revenue_growth", "Revenue growth", "pct"], ["ebitda", "EBITDA", "big"], ["ebit", "EBIT", "big"], ["net_income", "Net income", "big"],
  ["net_income_growth", "Net income growth", "pct"], ["eps_diluted", "EPS diluted", "n"], ["eps_growth", "EPS growth", "pct"], ["fcf", "Free cash flow", "big"],
  ["gross_margin", "Gross margin", "pct"], ["ebitda_margin", "EBITDA margin", "pct"], ["operating_margin", "Operating margin", "pct"], ["net_margin", "Net margin", "pct"],
  ["fcf_margin", "FCF margin", "pct"], ["roe", "ROE", "pct"], ["roic", "ROIC", "pct"], ["effective_tax_rate", "Effective tax rate", "pct"],
  ["debt_to_equity", "Debt / equity", "x"], ["net_debt", "Net debt", "big"], ["net_debt_to_ebitda", "Net debt / EBITDA", "x"], ["current_ratio", "Current ratio", "x"], ["capex", "Capex", "big"],
];
type Tab = "income" | "balance" | "cashflow" | "ratios" | "sec" | "chart";

export default function Financials({ panel }: WidgetProps) {
  const [symbol] = usePanelSymbol(panel);
  const [tab, setTab] = useState<Tab>("income");
  const [freq, setFreq] = useState<"annual" | "quarterly">("annual");
  const q = useEnv<Fund>(`/api/equity/${enc(symbol)}/financials?freq=${freq}`);
  const sec = useEnv<SecFacts>(tab === "sec" ? `/api/equity/${enc(symbol)}/sec/facts?freq=${freq}` : null, { retry: 0 });
  useReportProv(tab === "sec" ? sec.data : q.data);
  const d = q.data?.data;
  const periods = d?.periods ?? [];
  const chartOpt = useMemo(() => {
    if (!d) return {};
    const r = d.ratios;
    return {
      tooltip: TOOLTIP, legend: { textStyle: { color: "#a3a6ad", fontSize: 10 }, top: 0 }, grid: { left: 50, right: 40, top: 22, bottom: 20 },
      xAxis: { type: "category", data: periods, ...AX },
      yAxis: [{ type: "value", ...AX, axisLabel: { ...AX.axisLabel, formatter: (v: number) => big(v, 0) } }, { type: "value", ...AX, axisLabel: { ...AX.axisLabel, formatter: "{value}%" }, splitLine: { show: false } }],
      series: [
        { name: "Revenue", type: "bar", data: periods.map((p) => r[p]?.revenue ?? null), itemStyle: { color: "#4ea7ff" } },
        { name: "Net income", type: "bar", data: periods.map((p) => r[p]?.net_income ?? null), itemStyle: { color: "#26d67b" } },
        { name: "FCF", type: "bar", data: periods.map((p) => r[p]?.fcf ?? null), itemStyle: { color: "#b48cff" } },
        { name: "Op. margin %", type: "line", yAxisIndex: 1, data: periods.map((p) => r[p]?.operating_margin ?? null), itemStyle: { color: "#ff9e1b" } },
      ],
    };
  }, [d, periods]);
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <Seg opts={[{ id: "annual", label: "Annual" }, { id: "quarterly", label: "Quarterly" }]} value={freq} onChange={setFreq} />
        <span className="text-2xs text-mute">{d ? `${d.currency ?? ""} · ${periods.length} periods · values in units` : ""}</span>
      </div>
      <Tabs<Tab> tabs={[{ id: "income", label: "Income" }, { id: "balance", label: "Balance sheet" }, { id: "cashflow", label: "Cash flow" }, { id: "ratios", label: "Ratios & growth" }, { id: "chart", label: "Chart" }, { id: "sec", label: "SEC XBRL (as reported)" }]} value={tab} onChange={setTab} />
      <div className="flex-1 overflow-auto">
        {tab === "sec" ? (
          sec.isLoading ? <Loading /> : sec.isError ? <ErrorState error={sec.error} /> : sec.data && (() => {
            const lines = sec.data.data.lines;
            const ps = [...new Set(Object.values(lines).flatMap((l) => Object.keys(l)))].sort().slice(freq === "annual" ? -10 : -8);
            return (
              <table className="dt">
                <thead><tr><th className="l">Line (US-GAAP concept)</th>{ps.map((p) => <th key={p}>{p}</th>)}</tr></thead>
                <tbody>{Object.entries(lines).map(([k, v]) => (
                  <tr key={k}><td className="l" title={sec.data!.data.concepts[k]}>{k} <span className="text-mute text-2xs">{sec.data!.data.concepts[k].split(" ")[0]}</span></td>{ps.map((p) => <td key={p} className="num">{k === "EPSDiluted" ? fmt(v[p]) : big(v[p])}</td>)}</tr>
                ))}</tbody>
              </table>
            );
          })()
        ) : q.isLoading ? <Loading /> : q.isError && !q.data ? <ErrorState error={q.error} /> : d && (
          tab === "chart" ? <div className="h-full min-h-[200px]"><EChart option={chartOpt as never} /></div> :
          tab === "ratios" ? (
            <table className="dt">
              <thead><tr><th className="l">Metric (computed)</th>{periods.map((p) => <th key={p}>{p}</th>)}</tr></thead>
              <tbody>{RATIOS.map(([k, label, kind]) => (
                <tr key={k}><td className="l">{label}</td>{periods.map((p) => {
                  const v = d.ratios[p]?.[k];
                  return <td key={p} className={`num ${kind === "pct" && v != null && k.includes("growth") ? (v >= 0 ? "up" : "down") : ""}`}>{v == null ? NA : kind === "pct" ? pct(v, 1, k.includes("growth")) : kind === "x" ? fmt(v) + "x" : kind === "big" ? big(v) : fmt(v)}</td>;
                })}</tr>
              ))}</tbody>
            </table>
          ) : (
            <table className="dt">
              <thead><tr><th className="l">{tab === "income" ? "Income statement" : tab === "balance" ? "Balance sheet" : "Cash flow"}</th>{periods.map((p) => <th key={p}>{p}</th>)}</tr></thead>
              <tbody>{ORDER[tab].filter((k) => d.statements[tab][k]).map((k) => (
                <tr key={k}><td className={`l ${["TotalRevenue", "GrossProfit", "OperatingIncome", "NetIncome", "TotalAssets", "StockholdersEquity", "FreeCashFlow", "OperatingCashFlow"].includes(k) ? "text-amber" : ""}`}>{LABELS[k] ?? k}{d.line_sources?.[k] && <span className="text-warn" title={d.line_sources[k]}> †</span>}</td>
                  {periods.map((p) => <td key={p} className="num">{k.endsWith("EPS") ? fmt(d.statements[tab][k][p]) : big(d.statements[tab][k][p])}</td>)}</tr>
              ))}</tbody>
            </table>
          )
        )}
        {tab !== "sec" && tab !== "balance" && tab !== "cashflow" && <LineSources src={d?.line_sources} />}
      </div>
    </div>
  );
}
