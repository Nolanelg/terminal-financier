import { create } from "zustand";
import { persist } from "zustand/middleware";
import { DEFAULT_LINKS, PRESETS, type LinkGroup, type PanelDef, type Workspace } from "@/workspace/presets";
import { WIDGETS } from "@/widgets/registry";

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));

export interface TerminalState {
  workspaces: Workspace[];
  activeId: string;
  links: Record<LinkGroup, string>;
  focusedPanel: string | null;
  maximized: string | null;
  history: string[];
  helpOpen: boolean;
  tz: string;
  setActive: (id: string) => void;
  setLayout: (wsId: string, layout: { i: string; x: number; y: number; w: number; h: number }[]) => void;
  addPanel: (type: string, opts?: { link?: LinkGroup | null; config?: Record<string, unknown> }) => string;
  removePanel: (i: string) => void;
  setPanelConfig: (i: string, cfg: Record<string, unknown>) => void;
  setPanelLink: (i: string, link: LinkGroup | null) => void;
  setLink: (g: LinkGroup, symbol: string) => void;
  setFocused: (i: string | null) => void;
  toggleMax: (i: string) => void;
  maximize: (i: string | null) => void;
  pushHistory: (c: string) => void;
  setHelp: (b: boolean) => void;
  saveAs: (name: string) => string;
  renameWorkspace: (id: string, name: string) => void;
  deleteWorkspace: (id: string) => void;
  resetWorkspace: (id: string) => void;
  importWorkspaces: (ws: Workspace[]) => void;
  setTz: (tz: string) => void;
}

function activeWs(s: TerminalState): Workspace {
  return s.workspaces.find((w) => w.id === s.activeId) ?? s.workspaces[0];
}

function mapActive(s: TerminalState, fn: (w: Workspace) => Workspace): Workspace[] {
  return s.workspaces.map((w) => (w.id === s.activeId ? { ...fn(w), updatedAt: Date.now() } : w));
}

export const useTerminal = create<TerminalState>()(
  persist(
    (set, get) => ({
      workspaces: clone(PRESETS),
      activeId: "daily",
      links: { ...DEFAULT_LINKS },
      focusedPanel: null,
      maximized: null,
      history: [],
      helpOpen: false,
      tz: Intl.DateTimeFormat().resolvedOptions().timeZone,
      setActive: (id) => set({ activeId: id, maximized: null, focusedPanel: null }),
      setLayout: (wsId, layout) =>
        set((s) => ({
          workspaces: s.workspaces.map((w) => {
            if (w.id !== wsId) return w;
            const byId = new Map(layout.map((l) => [l.i, l]));
            let changed = false;
            const panels = w.panels.map((p) => {
              const l = byId.get(p.i);
              if (!l || (l.x === p.x && l.y === p.y && l.w === p.w && l.h === p.h)) return p;
              changed = true;
              return { ...p, x: l.x, y: l.y, w: l.w, h: l.h };
            });
            return changed ? { ...w, panels, updatedAt: Date.now() } : w;
          }),
        })),
      addPanel: (type, opts = {}) => {
        const def = WIDGETS[type];
        const id = `${type}-${Date.now().toString(36)}`;
        set((s) => ({
          workspaces: mapActive(s, (w) => {
            const maxY = w.panels.reduce((m, p) => Math.max(m, p.y + p.h), 0);
            const panel: PanelDef = {
              i: id, type, x: 0, y: maxY, w: def?.w ?? 8, h: def?.h ?? 12,
              link: opts.link !== undefined ? opts.link : def?.linkable ? "A" : null,
              config: opts.config ?? {},
            };
            return { ...w, panels: [...w.panels, panel] };
          }),
          focusedPanel: id,
        }));
        return id;
      },
      removePanel: (i) =>
        set((s) => ({ workspaces: mapActive(s, (w) => ({ ...w, panels: w.panels.filter((p) => p.i !== i) })),
          maximized: s.maximized === i ? null : s.maximized })),
      setPanelConfig: (i, cfg) =>
        set((s) => ({
          workspaces: s.workspaces.map((w) => ({
            ...w,
            panels: w.panels.map((p) => (p.i === i ? { ...p, config: { ...(p.config ?? {}), ...cfg } } : p)),
          })),
        })),
      setPanelLink: (i, link) =>
        set((s) => ({ workspaces: mapActive(s, (w) => ({ ...w, panels: w.panels.map((p) => (p.i === i ? { ...p, link } : p)) })) })),
      setLink: (g, symbol) => set((s) => ({ links: { ...s.links, [g]: symbol } })),
      setFocused: (i) => set({ focusedPanel: i }),
      toggleMax: (i) => set((s) => ({ maximized: s.maximized === i ? null : i })),
      maximize: (i) => set({ maximized: i }),
      pushHistory: (c) => set((s) => ({ history: [c, ...s.history.filter((h) => h !== c)].slice(0, 50) })),
      setHelp: (b) => set({ helpOpen: b }),
      saveAs: (name) => {
        const s = get();
        const id = `user-${Date.now().toString(36)}`;
        const ws: Workspace = { ...clone(activeWs(s)), id, name, preset: false, updatedAt: Date.now() };
        set({ workspaces: [...s.workspaces, ws], activeId: id });
        return id;
      },
      renameWorkspace: (id, name) =>
        set((s) => ({ workspaces: s.workspaces.map((w) => (w.id === id ? { ...w, name, updatedAt: Date.now() } : w)) })),
      deleteWorkspace: (id) =>
        set((s) => {
          const ws = s.workspaces.filter((w) => w.id !== id || w.preset);
          return { workspaces: ws, activeId: s.activeId === id ? "daily" : s.activeId };
        }),
      resetWorkspace: (id) =>
        set((s) => {
          const preset = PRESETS.find((p) => p.id === id);
          if (!preset) return {};
          return { workspaces: s.workspaces.map((w) => (w.id === id ? clone(preset) : w)), maximized: null };
        }),
      importWorkspaces: (incoming) =>
        set((s) => {
          const byId = new Map(s.workspaces.map((w) => [w.id, w]));
          for (const w of incoming) {
            const local = byId.get(w.id);
            if (!local || (w.updatedAt ?? 0) > (local.updatedAt ?? 0)) byId.set(w.id, w);
          }
          return { workspaces: [...byId.values()] };
        }),
      setTz: (tz) => set({ tz }),
    }),
    {
      name: "terminal-financier-v1",
      version: 1,
      partialize: (s) => ({ workspaces: s.workspaces, activeId: s.activeId, links: s.links, history: s.history, tz: s.tz }),
      merge: (persisted, current) => {
        const p = persisted as Partial<TerminalState>;
        const ws = p.workspaces ?? [];
        // make sure presets added in new versions appear
        const ids = new Set(ws.map((w) => w.id));
        const merged = [...ws, ...clone(PRESETS).filter((x) => !ids.has(x.id))];
        return { ...current, ...p, workspaces: merged };
      },
    },
  ),
);

export function useActiveWorkspace(): Workspace {
  return useTerminal((s) => s.workspaces.find((w) => w.id === s.activeId) ?? s.workspaces[0]);
}

/** Security attached to a panel: its link group's symbol, else its own config.symbol. */
export function usePanelSymbol(panel: PanelDef, fallback = "AAPL"): [string, (s: string) => void] {
  const links = useTerminal((s) => s.links);
  const setLink = useTerminal((s) => s.setLink);
  const setCfg = useTerminal((s) => s.setPanelConfig);
  if (panel.link) return [links[panel.link], (sym: string) => setLink(panel.link as LinkGroup, sym)];
  return [(panel.config?.symbol as string) ?? fallback, (sym: string) => setCfg(panel.i, { symbol: sym })];
}
