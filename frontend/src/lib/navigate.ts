import type { Action, SecFunc } from "./commands";
import { SEC_FUNCS } from "./commands";
import { useTerminal } from "@/state/store";
import { WIDGETS } from "@/widgets/registry";

/** Where each security function lands: workspace + panel type to maximise (if any). */
const FUNC_TARGET: Record<SecFunc, { ws: string; panel?: string; tab?: string }> = {
  DES: { ws: "equity" },
  GP: { ws: "equity", panel: "chart" },
  FA: { ws: "equity", panel: "financials" },
  DCF: { ws: "valuation" },
  N: { ws: "equity", panel: "news" },
  ANR: { ws: "equity", panel: "security", tab: "analysts" },
  HDS: { ws: "equity", panel: "security", tab: "holders" },
  RV: { ws: "equity", panel: "peers" },
  FIL: { ws: "equity", panel: "filings" },
  ALRT: { ws: "alerts", panel: "alerts" },
};

function ensurePanel(type: string, config?: Record<string, unknown>): string {
  const st = useTerminal.getState();
  const ws = st.workspaces.find((w) => w.id === st.activeId)!;
  const existing = ws.panels.find((p) => p.type === type);
  if (existing) {
    if (config) st.setPanelConfig(existing.i, config);
    return existing.i;
  }
  return st.addPanel(type, { config, link: WIDGETS[type]?.linkable ? "A" : null });
}

export function runAction(a: Action): { text: string; err?: boolean } {
  const st = useTerminal.getState();
  switch (a.kind) {
    case "help":
      st.setHelp(true);
      return { text: "Command reference opened (Esc to close)" };
    case "workspace": {
      st.setActive(a.id);
      const ws = st.workspaces.find((w) => w.id === a.id);
      return { text: `${ws?.name ?? a.id}` };
    }
    case "switchWs": {
      const n = Number(a.target);
      const ws = Number.isInteger(n) ? st.workspaces[n - 1] : st.workspaces.find((w) => w.name.toLowerCase().includes(a.target.toLowerCase()));
      if (!ws) return { text: `No workspace "${a.target}"`, err: true };
      st.setActive(ws.id);
      return { text: ws.name };
    }
    case "security": {
      const t = FUNC_TARGET[a.func];
      st.setLink("A", a.symbol);
      st.setActive(t.ws);
      if (t.panel) {
        const extra: Record<string, unknown> = {};
        if (t.tab) extra.tab = t.tab;
        if (a.func === "ALRT") extra.prefill = a.symbol;
        const id = ensurePanel(t.panel, Object.keys(extra).length ? extra : undefined);
        if (a.func !== "ALRT") useTerminal.getState().maximize(id);
      }
      return { text: `${a.symbol} <${a.func}> ${SEC_FUNCS[a.func]}` };
    }
    case "compare": {
      const id = ensurePanel("compare", { symbols: a.symbols });
      useTerminal.getState().maximize(id);
      return { text: `Compare ${a.symbols.join(" vs ")}` };
    }
    case "addWidget": {
      st.addPanel(a.type);
      return { text: `Added ${WIDGETS[a.type]?.title ?? a.type} panel` };
    }
    case "error":
      return { text: a.message, err: true };
  }
}
