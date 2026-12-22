import { useMemo } from "react";
import { Responsive, WidthProvider, type Layout } from "react-grid-layout";
import { useActiveWorkspace, useTerminal } from "@/state/store";
import { Panel } from "@/components/shell/Panel";

const Grid = WidthProvider(Responsive);
export const ROW_H = 22;

export function WorkspaceGrid() {
  const ws = useActiveWorkspace();
  const maximized = useTerminal((s) => s.maximized);
  const setLayout = useTerminal((s) => s.setLayout);
  const layout: Layout[] = useMemo(
    () => ws.panels.map((p) => ({ i: p.i, x: p.x, y: p.y, w: p.w, h: p.h, minW: 3, minH: 4 })),
    [ws.panels],
  );
  const max = maximized ? ws.panels.find((p) => p.i === maximized) : undefined;
  if (max) {
    return (
      <div className="absolute inset-0 p-[3px]">
        <Panel panel={max} />
      </div>
    );
  }
  if (!ws.panels.length) {
    return (
      <div className="empty p-6">
        Empty workspace. Type <span className="kbd">NEW CHART</span>, <span className="kbd">NEW NEWS</span>… in the command line,
        or use the <span className="text-amber">+ PANEL</span> menu.
      </div>
    );
  }
  return (
    <Grid
      key={ws.id}
      className="layout"
      layouts={{ lg: layout, md: layout, sm: layout.map((l) => ({ ...l, x: 0, w: 24 })) }}
      breakpoints={{ lg: 1400, md: 1000, sm: 0 }}
      cols={{ lg: 24, md: 24, sm: 24 }}
      rowHeight={ROW_H}
      margin={[3, 3]}
      containerPadding={[3, 3]}
      draggableHandle=".panel-drag"
      compactType="vertical"
      onLayoutChange={(cur, all) => {
        if (all.lg) setLayout(ws.id, all.lg);
        else setLayout(ws.id, cur);
      }}
    >
      {ws.panels.map((p) => (
        <div key={p.i}>
          <Panel panel={p} />
        </div>
      ))}
    </Grid>
  );
}
