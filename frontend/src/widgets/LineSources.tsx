const NAMES: Record<string, string> = { TotalRevenue: "Revenue", DilutedEPS: "EPS diluted" };

/** Names the origin of statement lines that Yahoo does not provide itself: sources are never mixed silently. */
export function LineSources({ src }: { src?: Record<string, string> }) {
  const lines = Object.entries(src ?? {});
  if (!lines.length) return null;
  return <div className="text-2xs text-warn">{lines.map(([k, v]) => <div key={k}>† {NAMES[k] ?? k}: {v}</div>)}</div>;
}
