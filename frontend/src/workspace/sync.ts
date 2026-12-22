import { useEffect, useRef } from "react";
import { api } from "@/lib/api";
import { useTerminal } from "@/state/store";
import type { Workspace } from "./presets";

/**
 * Persist workspaces to the local backend (SQLite) in addition to localStorage, so layouts survive a
 * browser data wipe and can be shared between browsers on the same machine.
 */
export function useWorkspaceSync() {
  const loaded = useRef(false);
  useEffect(() => {
    api.get<{ id: string; name: string; layout: Workspace }[]>("/api/workspaces")
      .then((rows) => {
        useTerminal.getState().importWorkspaces(rows.map((r) => r.layout).filter((w) => w && Array.isArray(w.panels)));
      })
      .catch(() => {})
      .finally(() => { loaded.current = true; });
    let timer: ReturnType<typeof setTimeout> | undefined;
    let last = new Map<string, number>();
    const unsub = useTerminal.subscribe((s) => {
      if (!loaded.current) return;
      clearTimeout(timer);
      timer = setTimeout(() => {
        const next = new Map<string, number>();
        for (const w of s.workspaces) {
          next.set(w.id, w.updatedAt ?? 0);
          if (w.updatedAt && last.get(w.id) !== w.updatedAt) {
            api.put(`/api/workspaces/${encodeURIComponent(w.id)}`, { name: w.name, layout: w }).catch(() => {});
          }
        }
        for (const id of last.keys()) if (!next.has(id)) api.del(`/api/workspaces/${encodeURIComponent(id)}`).catch(() => {});
        last = next;
      }, 1500);
    });
    return () => unsub();
  }, []);
}
