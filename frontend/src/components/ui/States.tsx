import { ApiError } from "@/lib/api";

export function Loading({ label = "Loading" }: { label?: string }) {
  return <div className="empty animate-pulse">{label}…</div>;
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const e = error as ApiError;
  const detail = e?.detail as { source?: string; message?: string } | string | undefined;
  const msg = typeof detail === "object" && detail ? `${detail.source ? detail.source + ": " : ""}${detail.message ?? ""}` : e?.message;
  return (
    <div className="p-2 text-xs" role="alert">
      <div className="text-down font-semibold uppercase">
        {e?.status === 0 ? "Backend unreachable" : e?.status === 404 ? "Not available" : "Source temporarily in error"}
      </div>
      <div className="text-dim mt-1 break-words">{msg || String(error)}</div>
      <div className="text-mute mt-1">No substitute data is shown.</div>
      {onRetry && <button className="btn mt-2" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="empty">{children}</div>;
}
