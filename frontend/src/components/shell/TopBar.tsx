import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useApi } from "@/lib/hooks";
import { api } from "@/lib/api";
import { useTerminal } from "@/state/store";

interface AlertEvent { id: number; message: string; triggered_at: string; seen: number }

const CLOCKS = [
  { label: "NY", tz: "America/New_York" }, { label: "LDN", tz: "Europe/London" }, { label: "PAR", tz: "Europe/Paris" },
  { label: "TKY", tz: "Asia/Tokyo" }, { label: "HKG", tz: "Asia/Hong_Kong" },
];

function Clock() {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <div className="flex items-center gap-3 num text-2xs">
      {CLOCKS.map((c) => (
        <span key={c.label} className="text-dim">
          <span className="text-mute mr-1">{c.label}</span>
          {now.toLocaleTimeString("en-GB", { timeZone: c.tz, hour: "2-digit", minute: "2-digit" })}
        </span>
      ))}
      <span className="text-amber">{now.toLocaleTimeString("en-GB")}</span>
    </div>
  );
}

export function TopBar() {
  const events = useApi<AlertEvent[]>("/api/alerts/events?unseen=true&limit=20", 20_000);
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const unseen = events.data ?? [];
  const setActive = useTerminal((s) => s.setActive);
  const setHelp = useTerminal((s) => s.setHelp);
  return (
    <div className="flex items-center h-[24px] bg-black border-b border-line px-2 gap-3 relative">
      <div className="flex items-center gap-2 select-none">
        <span className="bg-amber text-black font-bold num px-1.5 text-xs leading-[18px]">TF</span>
        <span className="text-amber font-semibold tracking-[0.18em] text-xs">TERMINAL FINANCIER</span>
      </div>
      <div className="flex-1" />
      <Clock />
      <button className="btn" onClick={() => setHelp(true)} title="Command reference (F1 / HELP)">Help</button>
      <button className={`btn ${unseen.length ? "border-warn text-warn" : ""}`} onClick={() => setOpen((o) => !o)} data-testid="alerts-bell"
        title="Triggered alerts">
        ALRT {unseen.length > 0 && <span className="num ml-1 bg-warn text-black px-1">{unseen.length}</span>}
      </button>
      {open && (
        <div className="absolute right-2 top-[23px] z-50 w-[420px] bg-[#0c0d10] border border-warn/60 shadow-2xl">
          <div className="flex items-center justify-between px-2 h-[20px] bg-head">
            <span className="text-warn text-xs uppercase">Triggered alerts</span>
            <div className="flex gap-1">
              <button className="btn" onClick={async () => { await api.post("/api/alerts/events/seen", {}); qc.invalidateQueries({ queryKey: ["/api/alerts/events?unseen=true&limit=20"] }); }}>Mark all read</button>
              <button className="btn" onClick={() => { setActive("alerts"); setOpen(false); }}>Manage</button>
            </div>
          </div>
          {unseen.length === 0 && <div className="empty">No new alert.</div>}
          {unseen.map((e) => (
            <div key={e.id} className="px-2 py-1 border-b border-line text-xs">
              <div className="text-fg">{e.message}</div>
              <div className="text-mute num text-2xs">{e.triggered_at} UTC</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
