/**
 * Keyboard command language (TICKER [PLACE] [FUNCTION]).
 *
 *   <MODULE>                 e.g. MARKET, ECO, NEWS, PORT           -> open module workspace
 *   <TICKER> [<EXCH>] [FUNC]  e.g. AAPL, AAPL US FA, MC FP DES, BTC-USD GP
 *   COMP <T1> <T2> ...        compare performance
 *   NEW <WIDGET>              add a panel to the current workspace
 *   WS <n|name>               switch workspace
 *   HELP / ?                  command reference
 */

export type Action =
  | { kind: "workspace"; id: string }
  | { kind: "security"; symbol: string; func: SecFunc }
  | { kind: "compare"; symbols: string[] }
  | { kind: "addWidget"; type: string }
  | { kind: "switchWs"; target: string }
  | { kind: "help" }
  | { kind: "error"; message: string };

export type SecFunc = "DES" | "GP" | "FA" | "DCF" | "N" | "ANR" | "HDS" | "RV" | "FIL" | "ALRT";

export interface ModuleCmd {
  cmd: string;
  aliases: string[];
  ws: string;
  label: string;
  key?: string;
}

export const MODULES: ModuleCmd[] = [
  { cmd: "HOME", aliases: ["BRIEF", "BRIEFING", "DAILY"], ws: "daily", label: "Daily briefing", key: "F1" },
  { cmd: "MARKET", aliases: ["WEI", "MKT", "MARKETS", "WORLD"], ws: "global", label: "Global markets overview", key: "F2" },
  { cmd: "EQUITY", aliases: ["EQ", "EQS", "STOCKS", "SCREEN"], ws: "equity", label: "Equity research & screener", key: "F3" },
  { cmd: "NEWS", aliases: ["N", "TOP", "CN"], ws: "news", label: "News & research", key: "F4" },
  { cmd: "ECON", aliases: ["ECO", "MACRO", "ECST"], ws: "macro", label: "Economic data", key: "F5" },
  { cmd: "FI", aliases: ["GOVT", "YC", "BONDS", "RATES", "FIXED"], ws: "fixed", label: "Fixed income & yield curves", key: "F6" },
  { cmd: "ETF", aliases: ["FUND", "FUNDS", "ETFS"], ws: "etf", label: "ETF & funds", key: "F7" },
  { cmd: "CRYPTO", aliases: ["CRY", "XBT", "COIN"], ws: "crypto", label: "Crypto markets", key: "F8" },
  { cmd: "FX", aliases: ["FXC", "CURRENCY", "FRD"], ws: "fxcmdty", label: "Forex & commodities", key: "F9" },
  { cmd: "CMDTY", aliases: ["COMDTY", "CMD", "GLCO", "COMMODITIES"], ws: "fxcmdty", label: "Commodities" },
  { cmd: "CB", aliases: ["CBANK", "CENTRAL", "FOMC", "ECB"], ws: "cb", label: "Central banks", key: "F10" },
  { cmd: "PORT", aliases: ["PRT", "PORTFOLIO", "PF"], ws: "portfolio", label: "Portfolio manager", key: "F11" },
  { cmd: "CAL", aliases: ["EVTS", "CALENDAR", "ECOC", "ERN"], ws: "calendar", label: "Economic & earnings calendar", key: "F12" },
  { cmd: "VAL", aliases: ["DCFM", "VALUATION"], ws: "valuation", label: "Valuation workspace" },
  { cmd: "ALRT", aliases: ["ALERTS", "ALERT"], ws: "alerts", label: "Alerts & data sources" },
  { cmd: "HIST", aliases: ["HISTORY"], ws: "history", label: "Daily history" },
  { cmd: "COT", aliases: [], ws: "cot", label: "Futures positioning (CFTC)" },
  { cmd: "SRC", aliases: ["SOURCES", "STATUS", "DQ"], ws: "alerts", label: "Data sources & quality" },
];

export const SEC_FUNCS: Record<SecFunc, string> = {
  DES: "Description & key statistics",
  GP: "Price chart",
  FA: "Financial statements & ratios",
  DCF: "Valuation (DCF / comps / DDM)",
  N: "Company news",
  ANR: "Analyst consensus",
  HDS: "Holders",
  RV: "Relative value / peers",
  FIL: "SEC filings",
  ALRT: "Create price alert",
};
const FUNC_ALIASES: Record<string, SecFunc> = {
  DES: "DES", Q: "DES", GP: "GP", GIP: "GP", CHART: "GP", FA: "FA", FS: "FA", DCF: "DCF", VAL: "DCF", WACC: "DCF",
  N: "N", CN: "N", NEWS: "N", ANR: "ANR", EE: "ANR", HDS: "HDS", RV: "RV", COMP: "RV", PEERS: "RV", FIL: "FIL",
  CF: "FIL", SEC: "FIL", ALRT: "ALRT",
};

/** Two-letter exchange codes -> Yahoo symbol suffix. */
export const EXCHANGES: Record<string, string> = {
  US: "", UN: "", UW: "", UQ: "", FP: ".PA", GY: ".DE", GR: ".DE", LN: ".L", NA: ".AS", IM: ".MI", SM: ".MC",
  SW: ".SW", SE: ".SW", BB: ".BR", DC: ".CO", SS: ".ST", NO: ".OL", FH: ".HE", ID: ".IR", PL: ".LS", AV: ".VI",
  JP: ".T", JT: ".T", HK: ".HK", CN: ".TO", CT: ".TO", AU: ".AX", AT: ".AX", KS: ".KS", IN: ".NS", IB: ".BO",
  SP: ".SI", BZ: ".SA", MM: ".MX",
};

export const WIDGET_ALIASES: Record<string, string> = {
  CHART: "chart", GP: "chart", MON: "monitor", MONITOR: "monitor", HEAT: "heatmap", HEATMAP: "heatmap", NEWS: "news",
  DES: "security", FA: "financials", DCF: "valuation", SCREEN: "screener", EQS: "screener", YC: "yieldcurve",
  CURVE: "yieldcurve", RATES: "rates", ECO: "macro", MACRO: "macro", ECST: "macrochart", CRYPTO: "crypto", FX: "fx",
  CMDTY: "commodities", ETF: "etf", PORT: "portfolio", CAL: "calendar", ALRT: "alerts", CB: "centralbanks",
  WATCH: "watchlist", W: "watchlist", COMP: "compare", SRC: "sources", FIL: "filings", BRIEF: "briefing", RV: "peers",
  HIST: "history", COT: "cot",
};

const lookup = new Map<string, ModuleCmd>();
for (const m of MODULES) {
  lookup.set(m.cmd, m);
  for (const a of m.aliases) lookup.set(a, m);
}

export function resolveSymbol(tokens: string[]): string {
  const [t, ex] = tokens;
  if (ex && ex in EXCHANGES && !t.includes(".") && !t.startsWith("^")) return t + EXCHANGES[ex];
  return t;
}

export function parseCommand(raw: string): Action {
  const s = raw.trim().replace(/\s+<?GO>?$/i, "").trim();
  if (!s) return { kind: "error", message: "Empty command" };
  if (s === "?") return { kind: "help" };
  const tokens = s.split(/\s+/).map((x) => x.toUpperCase());
  const head = tokens[0];
  if (head === "HELP" || head === "H") return { kind: "help" };
  if (head === "WS") {
    if (!tokens[1]) return { kind: "error", message: "WS needs a workspace number or name" };
    return { kind: "switchWs", target: s.split(/\s+/).slice(1).join(" ") };
  }
  if (head === "NEW" || head === "ADD") {
    const w = WIDGET_ALIASES[tokens[1] ?? ""];
    return w ? { kind: "addWidget", type: w } : { kind: "error", message: `Unknown panel type. Try: ${Object.keys(WIDGET_ALIASES).join(" ")}` };
  }
  if ((head === "COMP" || head === "COMPARE" || head === "CMP") && tokens.length > 1) {
    return { kind: "compare", symbols: tokens.slice(1).slice(0, 8) };
  }
  if (tokens.length === 1 && lookup.has(head)) return { kind: "workspace", id: lookup.get(head)!.ws };
  // security command: last token may be a function
  let func: SecFunc = "DES";
  let rest = tokens;
  const last = tokens[tokens.length - 1];
  if (tokens.length > 1 && FUNC_ALIASES[last]) {
    func = FUNC_ALIASES[last];
    rest = tokens.slice(0, -1);
  }
  if (rest.length > 2) return { kind: "error", message: `Cannot parse "${s}". Type HELP.` };
  if (!/^[\^A-Z0-9.\-=]{1,20}$/.test(rest[0])) return { kind: "error", message: `Invalid ticker "${rest[0]}"` };
  if (rest.length === 2 && !(rest[1] in EXCHANGES)) {
    return { kind: "error", message: `Unknown exchange code "${rest[1]}" (e.g. US, FP, GY, LN, NA, JP)` };
  }
  return { kind: "security", symbol: resolveSymbol(rest), func };
}

export interface Suggestion {
  value: string;
  label: string;
  kind: "module" | "function" | "security" | "history" | "widget";
  hint?: string;
}

export function moduleSuggestions(prefix: string): Suggestion[] {
  const p = prefix.trim().toUpperCase();
  if (!p) return [];
  const out: Suggestion[] = [];
  for (const m of MODULES) {
    const hit = [m.cmd, ...m.aliases].find((a) => a.startsWith(p));
    if (hit) out.push({ value: hit, label: m.label, kind: "module", hint: m.key });
  }
  return out.slice(0, 6);
}

export function functionSuggestions(input: string): Suggestion[] {
  const tokens = input.trim().toUpperCase().split(/\s+/);
  if (tokens.length < 1 || !tokens[0] || lookup.has(tokens[0])) return [];
  const base = input.trim().toUpperCase().endsWith(" ") ? tokens.join(" ") : tokens.join(" ");
  const sym = tokens.length >= 2 && tokens[1] in EXCHANGES ? tokens.slice(0, 2).join(" ") : tokens[0];
  const partial = tokens.length > (sym.split(" ").length) ? tokens[tokens.length - 1] : "";
  return (Object.keys(SEC_FUNCS) as SecFunc[])
    .filter((f) => !partial || f.startsWith(partial))
    .map((f) => ({ value: `${sym} ${f}`, label: SEC_FUNCS[f], kind: "function" as const }))
    .filter((x) => x.value !== base)
    .slice(0, 10);
}
