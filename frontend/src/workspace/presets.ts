/** Predefined workspaces. Grid = 24 columns, row height 22px. Users can modify and save copies. */
export type LinkGroup = "A" | "B" | "C" | "D";

export interface PanelDef {
  i: string;
  type: string;
  x: number;
  y: number;
  w: number;
  h: number;
  link?: LinkGroup | null;
  config?: Record<string, unknown>;
}

export interface Workspace {
  id: string;
  name: string;
  preset: boolean;
  panels: PanelDef[];
  updatedAt?: number;
}

const P = (type: string, x: number, y: number, w: number, h: number, extra: Partial<PanelDef> = {}): PanelDef => ({
  i: `${type}-${x}-${y}`,
  type,
  x,
  y,
  w,
  h,
  ...extra,
});

export const PRESETS: Workspace[] = [
  {
    id: "daily", name: "Daily Briefing", preset: true, panels: [
      P("briefing", 0, 0, 7, 22),
      P("monitor", 7, 0, 10, 15, { config: { group: "indices" } }),
      P("news", 17, 0, 7, 22, { config: { asset: "" } }),
      P("monitor", 7, 15, 5, 13, { config: { group: "fx" } }),
      P("monitor", 12, 15, 5, 13, { config: { group: "commodities" } }),
      P("calendar", 0, 22, 7, 16, { config: { compact: true } }),
      P("chart", 7, 28, 10, 10, { link: "C" }),
      P("alerts", 17, 22, 7, 16, { config: { compact: true } }),
    ],
  },
  {
    id: "global", name: "Global Markets", preset: true, panels: [
      P("monitor", 0, 0, 12, 19, { config: { group: "indices" } }),
      P("heatmap", 12, 0, 12, 19, { config: { universe: "world" } }),
      P("monitor", 0, 19, 8, 18, { config: { group: "fx" } }),
      P("monitor", 8, 19, 8, 18, { config: { group: "commodities" } }),
      P("chart", 16, 19, 8, 11, { link: "C" }),
      P("monitor", 16, 30, 8, 7, { config: { group: "us_yields" } }),
    ],
  },
  {
    id: "equity", name: "Equity Research", preset: true, panels: [
      P("security", 0, 0, 8, 24, { link: "A" }),
      P("chart", 8, 0, 9, 13, { link: "A" }),
      P("news", 17, 0, 7, 13, { link: "A" }),
      P("financials", 8, 13, 16, 15, { link: "A" }),
      P("peers", 0, 24, 8, 12, { link: "A" }),
      P("screener", 8, 28, 16, 14),
    ],
  },
  {
    id: "macro", name: "Macro Research", preset: true, panels: [
      P("macro", 0, 0, 12, 21, { config: { country: "US" } }),
      P("macro", 12, 0, 12, 21, { config: { country: "EA" } }),
      P("macrochart", 0, 21, 14, 17, { config: { series: ["US.cpi_yoy", "EA.cpi_yoy", "FR.cpi_yoy", "DE.cpi_yoy"] } }),
      P("imf", 14, 21, 10, 17, { config: { indicator: "NGDP_RPCH" } }),
    ],
  },
  {
    id: "fixed", name: "Fixed Income", preset: true, panels: [
      P("yieldcurve", 0, 0, 12, 18, { config: { country: "US" } }),
      P("yieldcurve", 12, 0, 12, 18, { config: { country: "EA" } }),
      P("rates", 0, 18, 14, 20),
      P("sovereigns", 14, 18, 10, 12),
      P("yieldcurve", 14, 30, 10, 8, { config: { country: "UK", compact: true } }),
    ],
  },
  {
    id: "crypto", name: "Crypto Markets", preset: true, panels: [
      P("crypto", 0, 0, 16, 26),
      P("chart", 16, 0, 8, 13, { link: "B" }),
      P("news", 16, 13, 8, 13, { config: { q: "bitcoin", gdelt: true } }),
      P("compare", 0, 26, 24, 12, { config: { symbols: ["BTC-USD", "ETH-USD", "SOL-USD", "^NDX", "GC=F"], range: "1y" } }),
    ],
  },
  {
    id: "portfolio", name: "Portfolio", preset: true, panels: [
      P("portfolio", 0, 0, 17, 38),
      P("watchlist", 17, 0, 7, 19),
      P("chart", 17, 19, 7, 19, { link: "A" }),
    ],
  },
  {
    id: "etf", name: "ETF & Funds", preset: true, panels: [
      P("etf", 0, 0, 24, 26),
      P("compare", 0, 26, 24, 12, { config: { symbols: ["CSPX.L", "IWDA.AS", "EIMI.L", "CNDX.L", "AGG"], range: "5y" } }),
    ],
  },
  {
    id: "fxcmdty", name: "FX & Commodities", preset: true, panels: [
      P("fx", 0, 0, 12, 13),
      P("monitor", 12, 0, 12, 19, { config: { group: "fx" } }),
      P("commodities", 0, 13, 12, 25),
      P("chart", 12, 19, 12, 19, { link: "D", config: { symbol: "GC=F" } }),
    ],
  },
  {
    id: "news", name: "News & Research", preset: true, panels: [
      P("news", 0, 0, 15, 38, { config: { full: true } }),
      P("news", 15, 0, 9, 19, { config: { category: "central_bank" } }),
      P("chart", 15, 19, 9, 19, { link: "A" }),
    ],
  },
  {
    id: "calendar", name: "Calendar", preset: true, panels: [
      P("calendar", 0, 0, 16, 38),
      P("centralbanks", 16, 0, 8, 38, { config: { compact: true } }),
    ],
  },
  {
    id: "cb", name: "Central Banks", preset: true, panels: [
      P("centralbanks", 0, 0, 15, 38),
      P("news", 15, 0, 9, 22, { config: { category: "central_bank" } }),
      P("macrochart", 15, 22, 9, 16, { config: { series: ["US.policy_rate", "EA.policy_rate", "UK.policy_rate", "JP.policy_rate"] } }),
    ],
  },
  {
    id: "valuation", name: "Valuation", preset: true, panels: [
      P("valuation", 0, 0, 16, 38, { link: "A" }),
      P("security", 16, 0, 8, 20, { link: "A" }),
      P("peers", 16, 20, 8, 18, { link: "A" }),
    ],
  },
  {
    id: "alerts", name: "Alerts & Sources", preset: true, panels: [
      P("alerts", 0, 0, 12, 38),
      P("sources", 12, 0, 12, 38),
    ],
  },
  {
    id: "history", name: "History", preset: true, panels: [
      P("history", 0, 0, 14, 38),
      P("briefing", 14, 0, 10, 38),
    ],
  },
  {
    id: "cot", name: "Positioning", preset: true, panels: [
      P("cot", 0, 0, 15, 30),
      P("commodities", 15, 0, 9, 30),
    ],
  },
];

export const DEFAULT_LINKS: Record<LinkGroup, string> = { A: "AAPL", B: "BTC-USD", C: "^GSPC", D: "GC=F" };
