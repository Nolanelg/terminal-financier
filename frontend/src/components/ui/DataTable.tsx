import { useMemo, useState, type ReactNode } from "react";

export interface Col<T> {
  key: string;
  label: string;
  render?: (r: T) => ReactNode;
  value?: (r: T) => number | string | null | undefined;
  align?: "l" | "r";
  width?: number;
  title?: string;
}

/** Dense sortable table. Click a header to sort (desc -> asc -> none). */
export function DataTable<T>({ rows, cols, rowKey, onRow, selected, group, initialSort, maxRows }: {
  rows: T[];
  cols: Col<T>[];
  rowKey: (r: T) => string;
  onRow?: (r: T) => void;
  selected?: string | null;
  group?: (r: T) => string | undefined;
  initialSort?: { key: string; dir: 1 | -1 };
  maxRows?: number;
}) {
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(initialSort ?? null);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const c = cols.find((x) => x.key === sort.key);
    if (!c) return rows;
    const val = c.value ?? ((r: T) => (r as Record<string, unknown>)[c.key] as number);
    return [...rows].sort((a, b) => {
      const va = val(a), vb = val(b);
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir;
    });
  }, [rows, sort, cols]);
  const shown = maxRows ? sorted.slice(0, maxRows) : sorted;
  let lastGroup: string | undefined;
  return (
    <table className="dt">
      <thead>
        <tr>
          {cols.map((c) => (
            <th key={c.key} className={`${c.align === "l" ? "l" : ""} sortable`} style={c.width ? { width: c.width } : undefined}
              title={c.title}
              onClick={() => setSort((s) => (!s || s.key !== c.key ? { key: c.key, dir: -1 } : s.dir === -1 ? { key: c.key, dir: 1 } : null))}>
              {c.label}{sort?.key === c.key ? (sort.dir === -1 ? " ▼" : " ▲") : ""}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {shown.map((r) => {
          const g = !sort && group ? group(r) : undefined;
          const head = g && g !== lastGroup ? ((lastGroup = g), (
            <tr key={`g-${g}`}><td className="group" colSpan={cols.length}>{g}</td></tr>
          )) : null;
          const k = rowKey(r);
          return [
            head,
            <tr key={k} className={`${onRow ? "clickable" : ""} ${selected === k ? "sel" : ""}`} onClick={onRow ? () => onRow(r) : undefined}>
              {cols.map((c) => (
                <td key={c.key} className={c.align === "l" ? "l" : ""}>
                  {c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "—")}
                </td>
              ))}
            </tr>,
          ];
        })}
      </tbody>
    </table>
  );
}
