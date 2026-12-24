import { bp, dirClass, pct, px, signed, isNum } from "@/lib/format";
import { useEffect, useRef, useState } from "react";

export function Pct({ v, dp = 2 }: { v: number | null | undefined; dp?: number }) {
  return <span className={`num ${dirClass(v)}`}>{pct(v, dp)}</span>;
}
/** Move of a price in %, or of a yield in basis points when the server gives them (``b``; null = unknown). */
export function Move({ v, b, dp = 2, className = "" }: { v: number | null | undefined; b?: number | null; dp?: number; className?: string }) {
  const bdp = dp > 1 ? 1 : 0;
  const x = isNum(b) ? Number(b.toFixed(bdp)) || 0 : b; // as displayed: a move that rounds to zero has no sign and no colour
  return <span className={`num ${className} ${dirClass(b === undefined ? v : x)}`}>{b === undefined ? pct(v, dp) : bp(x, bdp)}</span>;
}
export function Chg({ v, dp = 2 }: { v: number | null | undefined; dp?: number }) {
  return <span className={`num ${dirClass(v)}`}>{signed(v, dp)}</span>;
}
/** Price that flashes green/red when it changes between refreshes. */
export function Px({ v, fmt = px }: { v: number | null | undefined; fmt?: (x: number | null | undefined) => string }) {
  const prev = useRef<number | null | undefined>(v);
  const [cls, setCls] = useState("");
  useEffect(() => {
    if (isNum(prev.current) && isNum(v) && v !== prev.current) {
      setCls(v > prev.current ? "flash-up" : "flash-dn");
      const t = setTimeout(() => setCls(""), 1200);
      prev.current = v;
      return () => clearTimeout(t);
    }
    prev.current = v;
  }, [v]);
  return <span className={`num ${cls}`}>{fmt(v)}</span>;
}
