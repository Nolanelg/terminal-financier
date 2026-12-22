import { useState } from "react";
import { useTerminal } from "@/state/store";
import { WIDGETS } from "@/widgets/registry";

export function WorkspaceTabs() {
  const workspaces = useTerminal((s) => s.workspaces);
  const activeId = useTerminal((s) => s.activeId);
  const st = useTerminal.getState();
  const [menu, setMenu] = useState(false);
  const active = workspaces.find((w) => w.id === activeId);
  return (
    <div className="flex items-center h-[22px] bg-[#08090b] border-b border-line text-xs" data-testid="ws-tabs">
      <div className="flex flex-1 overflow-x-auto h-full no-scrollbar" title="Scroll with the mouse wheel to see all workspaces"
        onWheel={(e) => { if (e.deltaY) e.currentTarget.scrollLeft += e.deltaY; }}>
        {workspaces.map((w, i) => (
          <button key={w.id} onClick={() => st.setActive(w.id)} title={`WS ${i + 1}${i < 9 ? ` — Alt+${i + 1}` : ""}`}
            className={`px-2.5 h-full whitespace-nowrap flex-none border-r border-line ${w.id === activeId ? "bg-amber text-black font-semibold" : "text-dim hover:text-fg"}`}>
            <span className="num text-2xs opacity-70 mr-1">{i + 1}</span>{w.name}{!w.preset && " *"}
          </button>
        ))}
      </div>
      <div className="relative flex items-center gap-1 px-1">
        <button className="btn" onClick={() => setMenu((m) => !m)} aria-haspopup>+ Panel</button>
        <button className="btn" title="Save the current layout as a new personal workspace"
          onClick={() => { const n = prompt("Name of the new workspace", `${active?.name ?? "My"} (copy)`); if (n) st.saveAs(n); }}>Save as</button>
        {active?.preset ? (
          <button className="btn" title="Restore the original layout of this preset" onClick={() => st.resetWorkspace(active.id)}>Reset</button>
        ) : (
          <>
            <button className="btn" onClick={() => { const n = prompt("Rename workspace", active?.name); if (n && active) st.renameWorkspace(active.id, n); }}>Rename</button>
            <button className="btn btn-danger" onClick={() => active && confirm(`Delete workspace "${active.name}"?`) && st.deleteWorkspace(active.id)}>Delete</button>
          </>
        )}
        {menu && (
          <div className="absolute right-0 top-[21px] z-50 w-[330px] max-h-[70vh] overflow-y-auto bg-[#0c0d10] border border-line2 shadow-2xl" onMouseLeave={() => setMenu(false)}>
            {Object.values(WIDGETS).map((w) => (
              <button key={w.type} className="flex w-full items-center gap-2 px-2 h-[20px] hover:bg-head text-left"
                onClick={() => { st.addPanel(w.type); setMenu(false); }}>
                <span className="num text-2xs text-amber w-[46px]">{w.mnemo}</span>
                <span className="text-fg text-xs w-[120px] truncate">{w.title}</span>
                <span className="text-mute text-2xs truncate flex-1">{w.desc}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
