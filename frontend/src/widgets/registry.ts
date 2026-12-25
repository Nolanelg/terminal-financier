import { lazy, type ComponentType, type LazyExoticComponent } from "react";
import type { PanelDef } from "@/workspace/presets";

export interface WidgetProps { panel: PanelDef }

export interface WidgetDef {
  type: string;
  title: string;
  mnemo: string;
  desc: string;
  w: number;
  h: number;
  linkable?: boolean; // follows a security link group
  component: LazyExoticComponent<ComponentType<WidgetProps>>;
}

const L = (f: () => Promise<{ default: ComponentType<WidgetProps> }>) => lazy(f);


export const WIDGETS: Record<string, WidgetDef> = {
  briefing: { type: "briefing", title: "Daily Briefing", mnemo: "BRIEF", desc: "Automated market briefing, unusual moves", w: 7, h: 22, component: L(() => import("./Briefing")) },
  monitor: { type: "monitor", title: "Market Monitor", mnemo: "WEI", desc: "Indices / FX / commodities / yields / crypto with 1D-1Y performance", w: 10, h: 15, component: L(() => import("./Monitor")) },
  heatmap: { type: "heatmap", title: "Heatmap", mnemo: "IMAP", desc: "World indices, US sectors, mega caps, CAC 40", w: 12, h: 18, component: L(() => import("./Heatmap")) },
  chart: { type: "chart", title: "Price Chart", mnemo: "GP", desc: "Candles, volume, moving averages, comparison", w: 10, h: 13, linkable: true, component: L(() => import("./Chart")) },
  security: { type: "security", title: "Security Description", mnemo: "DES", desc: "Company profile, statistics, ratios, holders, analysts", w: 8, h: 24, linkable: true, component: L(() => import("./Security")) },
  financials: { type: "financials", title: "Financial Analysis", mnemo: "FA", desc: "Income statement, balance sheet, cash flow, ratios, SEC XBRL", w: 16, h: 16, linkable: true, component: L(() => import("./Financials")) },
  peers: { type: "peers", title: "Relative Value", mnemo: "RV", desc: "Peers multiples comparison", w: 8, h: 12, linkable: true, component: L(() => import("./Peers")) },
  filings: { type: "filings", title: "SEC Filings", mnemo: "FIL", desc: "EDGAR filings list (10-K, 10-Q, 8-K...)", w: 8, h: 14, linkable: true, component: L(() => import("./Filings")) },
  valuation: { type: "valuation", title: "Valuation", mnemo: "DCF", desc: "DCF, WACC, sensitivity, scenarios, comps, DDM", w: 16, h: 36, linkable: true, component: L(() => import("./Valuation")) },
  screener: { type: "screener", title: "Equity Screener", mnemo: "EQS", desc: "Multi-criteria stock screener with saved screens", w: 16, h: 16, component: L(() => import("./Screener")) },
  news: { type: "news", title: "News", mnemo: "N", desc: "Aggregated news with filters", w: 8, h: 18, linkable: false, component: L(() => import("./News")) },
  yieldcurve: { type: "yieldcurve", title: "Yield Curve", mnemo: "GC", desc: "US / euro area / UK curves vs history", w: 12, h: 16, component: L(() => import("./YieldCurve")) },
  rates: { type: "rates", title: "Key Rates", mnemo: "IRSB", desc: "Policy & money-market rates, spreads, breakevens, credit", w: 14, h: 20, component: L(() => import("./Rates")) },
  sovereigns: { type: "sovereigns", title: "Sovereign 10Y", mnemo: "GOVT", desc: "10Y sovereign yields & spreads vs Bund", w: 10, h: 12, component: L(() => import("./Sovereigns")) },
  macro: { type: "macro", title: "Economic Dashboard", mnemo: "ECO", desc: "Country macro dashboard", w: 12, h: 21, component: L(() => import("./Macro")) },
  macrochart: { type: "macrochart", title: "Economic Series", mnemo: "ECST", desc: "Chart & compare any catalogued macro series", w: 14, h: 16, component: L(() => import("./MacroChart")) },
  imf: { type: "imf", title: "Cross-Country (IMF WEO)", mnemo: "WEO", desc: "Annual cross-country comparison with projections", w: 10, h: 16, component: L(() => import("./Imf")) },
  crypto: { type: "crypto", title: "Crypto Markets", mnemo: "CRYPTO", desc: "Top 100, dominance, sentiment", w: 16, h: 26, component: L(() => import("./Crypto")) },
  fx: { type: "fx", title: "FX Cross Rates", mnemo: "FXC", desc: "Major currencies cross matrix", w: 12, h: 13, component: L(() => import("./Fx")) },
  commodities: { type: "commodities", title: "Commodities", mnemo: "GLCO", desc: "Futures with contract specs + EIA spot", w: 12, h: 25, component: L(() => import("./Commodities")) },
  etf: { type: "etf", title: "ETF & Funds", mnemo: "ETF", desc: "ETF universe, holdings, sectors, comparison", w: 24, h: 26, component: L(() => import("./Etf")) },
  portfolio: { type: "portfolio", title: "Portfolio Manager", mnemo: "PORT", desc: "Positions, transactions, allocation, performance, risk", w: 17, h: 38, component: L(() => import("./Portfolio")) },
  watchlist: { type: "watchlist", title: "Watchlist", mnemo: "W", desc: "Personal watchlist with live quotes", w: 7, h: 18, component: L(() => import("./Watchlist")) },
  calendar: { type: "calendar", title: "Calendar", mnemo: "EVTS", desc: "Economic releases, earnings, central banks, dividends", w: 16, h: 30, component: L(() => import("./Calendar")) },
  centralbanks: { type: "centralbanks", title: "Central Banks", mnemo: "CB", desc: "Policy rates, decisions, meetings, balance sheets", w: 15, h: 30, component: L(() => import("./CentralBanks")) },
  alerts: { type: "alerts", title: "Alerts", mnemo: "ALRT", desc: "Price, change, macro, earnings, news, crypto alerts", w: 12, h: 24, component: L(() => import("./Alerts")) },
  history: { type: "history", title: "History", mnemo: "HIST", desc: "What the terminal showed each day, against current prices", w: 14, h: 30, component: L(() => import("./History")) },
  cot: { type: "cot", title: "Futures Positioning (COT)", mnemo: "COT", desc: "CFTC net positions of funds and asset managers, 3-year history", w: 14, h: 30, component: L(() => import("./Cot")) },
  compare: { type: "compare", title: "Compare", mnemo: "COMP", desc: "Normalized performance, risk & correlation", w: 16, h: 14, component: L(() => import("./Compare")) },
  sources: { type: "sources", title: "Data Sources", mnemo: "SRC", desc: "Provider health, quotas, terms", w: 12, h: 24, component: L(() => import("./Sources")) },
};
