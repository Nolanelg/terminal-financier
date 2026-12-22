export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className={`tab ${value === t.id ? "on" : ""}`} onClick={() => onChange(t.id)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Seg<T extends string>({ opts, value, onChange }: { opts: (T | { id: T; label: string })[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="flex gap-px">
      {opts.map((o) => {
        const id = typeof o === "string" ? o : o.id;
        const label = typeof o === "string" ? o : o.label;
        return (
          <button key={id} className={`btn ${value === id ? "on" : ""}`} onClick={() => onChange(id)}>{label}</button>
        );
      })}
    </div>
  );
}
