import { useEffect } from "react";
import { TopBar } from "@/components/shell/TopBar";
import { TickerTape } from "@/components/shell/TickerTape";
import { CommandBar } from "@/components/shell/CommandBar";
import { NavBar } from "@/components/shell/NavBar";
import { WorkspaceTabs } from "@/components/shell/WorkspaceTabs";
import { StatusBar } from "@/components/shell/StatusBar";
import { HelpOverlay } from "@/components/shell/HelpOverlay";
import { WorkspaceGrid } from "@/workspace/WorkspaceGrid";
import { useTerminal } from "@/state/store";
import { MODULES } from "@/lib/commands";
import { useWorkspaceSync } from "@/workspace/sync";

export default function App() {
  useWorkspaceSync();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const st = useTerminal.getState();
      const fk = /^F(\d{1,2})$/.exec(e.key);
      if (fk) {
        const m = MODULES.find((x) => x.key === e.key);
        if (m) {
          e.preventDefault();
          if (m.cmd === "HOME" && e.key === "F1" && e.shiftKey) st.setHelp(true);
          else st.setActive(m.ws);
        }
      } else if (e.altKey && /^[1-9]$/.test(e.key)) {
        const ws = st.workspaces[Number(e.key) - 1];
        if (ws) {
          e.preventDefault();
          st.setActive(ws.id);
        }
      } else if (e.key === "Escape" && st.maximized && !(e.target as HTMLElement)?.closest?.("input")) {
        st.maximize(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <div className="h-full flex flex-col">
      <TopBar />
      <TickerTape />
      <CommandBar />
      <div className="flex flex-1 min-h-0">
        <NavBar />
        <main className="flex-1 flex flex-col min-w-0">
          <WorkspaceTabs />
          <div className="flex-1 overflow-y-auto overflow-x-hidden relative" data-testid="workspace">
            <WorkspaceGrid />
          </div>
        </main>
      </div>
      <StatusBar />
      <HelpOverlay />
    </div>
  );
}
