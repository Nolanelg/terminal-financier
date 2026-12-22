/** Number formatting helpers - all null-safe, return "—" for missing values (never 0). */
export const NA = "—";

export function isNum(x: unknown): x is number {
  return typeof x === "number" && Number.isFinite(x);
}

export function fmt(x: number | null | undefined, dp = 2): string {
  if (!isNum(x)) return NA;
  return x.toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp });
}

/** Adaptive precision for prices (FX needs 4-5 dp, indices 2). */
export function px(x: number | null | undefined): string {
  if (!isNum(x)) return NA;
  const a = Math.abs(x);
  const dp = a >= 1000 ? 2 : a >= 10 ? 2 : a >= 1 ? 4 : a >= 0.01 ? 4 : 6;
  return fmt(x, dp);
}

export function pct(x: number | null | undefined, dp = 2, sign = true): string {
  if (!isNum(x)) return NA;
  return `${sign && x > 0 ? "+" : ""}${x.toFixed(dp)}%`;
}

export function signed(x: number | null | undefined, dp = 2): string {
  if (!isNum(x)) return NA;
  return `${x > 0 ? "+" : ""}${fmt(x, dp)}`;
}

export function big(x: number | null | undefined, dp = 2): string {
  if (!isNum(x)) return NA;
  const a = Math.abs(x);
  const s = x < 0 ? "-" : "";
  if (a >= 1e12) return `${s}${(a / 1e12).toFixed(dp)}T`;
  if (a >= 1e9) return `${s}${(a / 1e9).toFixed(dp)}B`;
  if (a >= 1e6) return `${s}${(a / 1e6).toFixed(dp)}M`;
  if (a >= 1e3) return `${s}${(a / 1e3).toFixed(dp)}K`;
  return `${s}${a.toFixed(dp)}`;
}

export function bp(x: number | null | undefined, dp = 0): string {
  if (!isNum(x)) return NA;
  return `${x > 0 ? "+" : ""}${x.toFixed(dp)}bp`;
}

export function dirClass(x: number | null | undefined): string {
  if (!isNum(x) || x === 0) return "flat";
  return x > 0 ? "up" : "down";
}

export function ts(t: number | string | null | undefined, withTime = true): string {
  if (t === null || t === undefined || t === "") return NA;
  const d = typeof t === "number" ? new Date(t * 1000) : new Date(t);
  if (Number.isNaN(d.getTime())) return NA;
  const date = d.toLocaleDateString("en-CA");
  return withTime ? `${date} ${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}` : date;
}

export function ago(t: number | string | null | undefined): string {
  if (t === null || t === undefined) return NA;
  const ms = typeof t === "number" ? t * 1000 : new Date(t).getTime();
  const s = Math.round((Date.now() - ms) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

/** Heat colour for a % change, scaled to +/- cap. */
export function heat(x: number | null | undefined, cap = 3): string {
  if (!isNum(x)) return "#1a1c20";
  const k = Math.max(-1, Math.min(1, x / cap));
  if (k >= 0) {
    const g = Math.round(40 + 140 * k);
    return `rgb(${Math.round(18 - 10 * k)}, ${g}, ${Math.round(40 + 30 * k)})`;
  }
  const r = Math.round(40 + 170 * -k);
  return `rgb(${r}, ${Math.round(28 - 10 * -k)}, ${Math.round(32 - 10 * -k)})`;
}
