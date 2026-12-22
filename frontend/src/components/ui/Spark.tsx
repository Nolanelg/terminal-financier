/** Minimal SVG sparkline, coloured by direction over the window. */
export function Spark({ data, w = 70, h = 16 }: { data: number[]; w?: number; h?: number }) {
  const v = data.filter((x) => Number.isFinite(x));
  if (v.length < 2) return <svg width={w} height={h} />;
  const min = Math.min(...v);
  const max = Math.max(...v);
  const r = max - min || 1;
  const pts = v.map((y, i) => `${((i / (v.length - 1)) * w).toFixed(1)},${(h - 1 - ((y - min) / r) * (h - 2)).toFixed(1)}`).join(" ");
  const up = v[v.length - 1] >= v[0];
  return (
    <svg width={w} height={h} className="inline-block align-middle">
      <polyline points={pts} fill="none" stroke={up ? "var(--up)" : "var(--down)"} strokeWidth="1" />
    </svg>
  );
}
