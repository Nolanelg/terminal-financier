import { MODULES } from "@/lib/commands";
import { useTerminal } from "@/state/store";

const ITEMS = MODULES.filter((m) => m.cmd !== "CMDTY" && m.cmd !== "SRC");

/** Permanent left navigation: one row per module, with its command mnemonic and F-key. */
export function NavBar() {
  const active = useTerminal((s) => s.activeId);
  const setActive = useTerminal((s) => s.setActive);
  return (
    <nav className="w-[132px] flex-none border-r border-line bg-[#050506] flex flex-col overflow-y-auto" aria-label="Modules">
      {ITEMS.map((m) => (
        <button key={m.cmd} onClick={() => setActive(m.ws)} title={`${m.label} — command ${m.cmd}${m.key ? ` / ${m.key}` : ""}`}
          className={`flex items-center gap-1 px-1.5 h-[22px] text-left border-l-2 ${active === m.ws ? "border-amber bg-[#1a1206] text-amber" : "border-transparent text-dim hover:text-fg hover:bg-head"}`}>
          <span className="num text-2xs w-[44px] text-amber/80">{m.cmd}</span>
          <span className="text-xs truncate flex-1">{m.label.split(" ")[0] === "Economic" && m.cmd === "CAL" ? "Calendar" : shortLabel(m.label)}</span>
          {m.key && <span className="text-[9px] text-mute num">{m.key}</span>}
        </button>
      ))}
      <div className="mt-auto p-1.5 text-[9.5px] text-mute leading-tight border-t border-line">
        Data: public free sources. Quotes delayed unless marked real-time. Not investment advice.
      </div>
    </nav>
  );
}

function shortLabel(l: string) {
  const map: Record<string, string> = {
    "Daily briefing": "Briefing", "Global markets overview": "Markets", "Equity research & screener": "Equities",
    "News & research": "News", "Economic data": "Economy", "Fixed income & yield curves": "Fixed Inc.", "ETF & funds": "ETF/Funds",
    "Crypto markets": "Crypto", "Forex & commodities": "FX/Cmdty", "Central banks": "Central Bk", "Portfolio manager": "Portfolio",
    "Economic & earnings calendar": "Calendar", "Valuation workspace": "Valuation", "Alerts & data sources": "Alerts/Src",
    "Daily history": "History", "Futures positioning (CFTC)": "Futures",
  };
  return map[l] ?? l;
}
