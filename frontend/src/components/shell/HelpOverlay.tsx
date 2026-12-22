import { useEffect } from "react";
import { MODULES, SEC_FUNCS, EXCHANGES, WIDGET_ALIASES } from "@/lib/commands";
import { useTerminal } from "@/state/store";

export function HelpOverlay() {
  const open = useTerminal((s) => s.helpOpen);
  const setHelp = useTerminal((s) => s.setHelp);
  useEffect(() => {
    const f = (e: KeyboardEvent) => e.key === "Escape" && setHelp(false);
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [setHelp]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[100] bg-black/70 flex items-start justify-center pt-16" onClick={() => setHelp(false)}>
      <div className="w-[980px] max-w-[95vw] max-h-[80vh] overflow-y-auto bg-[#0a0b0d] border border-amber" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Help">
        <div className="flex items-center bg-amber text-black px-2 h-[22px] font-semibold text-xs">
          HELP &lt;GO&gt; — COMMAND REFERENCE<span className="flex-1" /><button onClick={() => setHelp(false)}>ESC ✕</button>
        </div>
        <div className="grid grid-cols-3 gap-4 p-3 text-xs">
          <div>
            <div className="section-title">Modules</div>
            {MODULES.map((m) => (
              <div key={m.cmd} className="flex gap-2"><span className="num text-amber w-[60px]">{m.cmd}</span><span className="text-dim flex-1">{m.label}</span><span className="text-mute num">{m.key}</span></div>
            ))}
            <div className="text-mute mt-1">Aliases: {MODULES.flatMap((m) => m.aliases).join(" ")}</div>
          </div>
          <div>
            <div className="section-title">Security functions — &lt;TICKER&gt; [EXCH] &lt;FUNC&gt;</div>
            {Object.entries(SEC_FUNCS).map(([k, v]) => (
              <div key={k} className="flex gap-2"><span className="num text-violet w-[44px]">{k}</span><span className="text-dim">{v}</span></div>
            ))}
            <div className="mt-2 text-dim">Examples: <span className="num text-cyan">AAPL</span>, <span className="num text-cyan">MSFT FA</span>, <span className="num text-cyan">MC FP DES</span>, <span className="num text-cyan">SAP GY DCF</span>, <span className="num text-cyan">^GSPC GP</span>, <span className="num text-cyan">EURUSD=X GP</span>, <span className="num text-cyan">BTC-USD GP</span></div>
            <div className="section-title mt-3">Exchange codes</div>
            <div className="text-dim num text-2xs leading-4">{Object.entries(EXCHANGES).map(([k, v]) => `${k}→${v || "(US)"}`).join("  ")}</div>
          </div>
          <div>
            <div className="section-title">Workspace</div>
            <div className="text-dim leading-5">
              <div><span className="num text-amber">COMP</span> AAPL MSFT ^GSPC — compare</div>
              <div><span className="num text-amber">NEW</span> &lt;PANEL&gt; — add a panel: <span className="num text-2xs">{Object.keys(WIDGET_ALIASES).join(" ")}</span></div>
              <div><span className="num text-amber">WS</span> 3 / WS macro — switch workspace</div>
              <div className="mt-2">Drag panels by their title bar, resize from the corner. Coloured squares link panels to a shared security (A orange, B blue, C green, D violet): click to cycle.</div>
              <div className="mt-2">Layouts are saved automatically (browser + local database). <b>Save as</b> creates a personal copy; <b>Reset</b> restores a preset.</div>
            </div>
            <div className="section-title mt-3">Keyboard</div>
            <div className="text-dim leading-5">
              <div><span className="kbd">Ctrl+K</span> <span className="kbd">/</span> or just start typing — command line</div>
              <div><span className="kbd">Tab</span> complete · <span className="kbd">↑</span> history · <span className="kbd">Esc</span> cancel / restore panel</div>
              <div><span className="kbd">F1</span>…<span className="kbd">F12</span> modules · <span className="kbd">Alt+1</span>…<span className="kbd">9</span> workspaces</div>
            </div>
            <div className="section-title mt-3">Data transparency</div>
            <div className="text-dim">Every panel shows a source badge: ● green real-time / ok, ● yellow delayed, ● blue historical/EOD, ● orange stale, ● red error. Hover for source, timestamps, unit and caveats.</div>
          </div>
        </div>
      </div>
    </div>
  );
}
