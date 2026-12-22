import { Component, createContext, Suspense, useContext, useEffect, useState, type ReactNode } from "react";
import { useTerminal } from "@/state/store";
import { WIDGETS } from "@/widgets/registry";
import type { LinkGroup, PanelDef } from "@/workspace/presets";
import type { Provenance } from "@/lib/types";
import { SourceBadge } from "@/components/ui/SourceBadge";
import { Loading } from "@/components/ui/States";

interface PanelCtx { setProv: (p?: Provenance, errors?: string[]) => void; setSubtitle: (s?: string) => void }
const Ctx = createContext<PanelCtx>({ setProv: () => {}, setSubtitle: () => {} });
export const usePanel = () => useContext(Ctx);

/** Report a query's provenance to the panel header badge. */
export function useReportProv(env?: { provenance: Provenance; errors: string[] } | null) {
  const { setProv } = usePanel();
  useEffect(() => {
    setProv(env?.provenance, env?.errors);
  }, [env, setProv]);
}

const GROUPS: (LinkGroup | null)[] = ["A", "B", "C", "D", null];

class Boundary extends Component<{ children: ReactNode }, { err: Error | null }> {
  state = { err: null as Error | null };
  static getDerivedStateFromError(err: Error) { return { err }; }
  render() {
    if (this.state.err) return <div className="p-2 text-xs text-down">Panel crashed: {this.state.err.message}
      <button className="btn ml-2" onClick={() => this.setState({ err: null })}>Reload</button></div>;
    return this.props.children;
  }
}

export function Panel({ panel }: { panel: PanelDef }) {
  const def = WIDGETS[panel.type];
  const focused = useTerminal((s) => s.focusedPanel === panel.i);
  const links = useTerminal((s) => s.links);
  const { setFocused, removePanel, toggleMax, setPanelLink } = useTerminal.getState();
  const maximized = useTerminal((s) => s.maximized === panel.i);
  const [prov, setProvState] = useState<{ p?: Provenance; e?: string[] }>({});
  const [subtitle, setSubtitle] = useState<string | undefined>();
  const [ctx] = useState<PanelCtx>(() => ({ setProv: (p, e) => setProvState({ p, e }), setSubtitle }));
  if (!def) return <div className="panel"><div className="p-2 text-down">Unknown panel type {panel.type}</div></div>;
  const Comp = def.component;
  const cycleLink = () => {
    const idx = GROUPS.indexOf(panel.link ?? null);
    setPanelLink(panel.i, GROUPS[(idx + 1) % GROUPS.length]);
  };
  const linkedSym = panel.link ? links[panel.link] : undefined;
  return (
    <Ctx.Provider value={ctx}>
      <section className={`panel ${focused ? "focused" : ""}`} onMouseDownCapture={() => !focused && setFocused(panel.i)} data-panel={panel.type}>
        <header className="panel-head">
          <span className="mnemo">{def.mnemo}</span>
          {def.linkable && (
            <span className={`link-chip link-${panel.link ?? "none"}`} onClick={cycleLink}
              title={`Security link group ${panel.link ?? "none"} - click to change. Panels in the same colour share the selected security.`} />
          )}
          <div className="panel-drag">
            <span className="title">{def.title}</span>
            {linkedSym && <span className="sym text-xs">{linkedSym}</span>}
            {subtitle && <span className="text-dim text-xs truncate">{subtitle}</span>}
          </div>
          <SourceBadge p={prov.p} errors={prov.e} />
          <button className="icon-btn" title="Maximize / restore (double-click header)" onClick={() => toggleMax(panel.i)}>{maximized ? "▭" : "□"}</button>
          <button className="icon-btn" title="Close panel" onClick={() => removePanel(panel.i)}>✕</button>
        </header>
        <div className="panel-body">
          <Boundary>
            <Suspense fallback={<Loading />}>
              <Comp panel={panel} />
            </Suspense>
          </Boundary>
        </div>
      </section>
    </Ctx.Provider>
  );
}
