import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, enc } from "@/lib/api";
import { functionSuggestions, moduleSuggestions, parseCommand, type Suggestion } from "@/lib/commands";
import { useTerminal } from "@/state/store";
import { runAction } from "@/lib/navigate";
import type { Envelope } from "@/lib/types";

interface SearchHit { symbol: string; name: string; type: string; exchange: string; sector?: string }

function useDebounced<T>(v: T, ms: number) {
  const [d, setD] = useState(v);
  useEffect(() => {
    const t = setTimeout(() => setD(v), ms);
    return () => clearTimeout(t);
  }, [v, ms]);
  return d;
}

export function CommandBar() {
  const [value, setValue] = useState("");
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(0);
  const [msg, setMsg] = useState<{ text: string; err?: boolean } | null>(null);
  const [histIdx, setHistIdx] = useState(-1);
  const navigated = useRef(false);
  const input = useRef<HTMLInputElement>(null);
  const history = useTerminal((s) => s.history);
  const q = useDebounced(value.trim(), 180);
  const searchable = q.length >= 2 && !q.includes(" ") && !/^(HELP|WS|NEW|COMP)$/i.test(q);
  const search = useQuery({
    queryKey: ["search", q.toLowerCase()],
    queryFn: () => api.env<SearchHit[]>(`/api/market/search?q=${enc(q)}`),
    enabled: searchable,
    staleTime: 3600_000,
  });

  const suggestions: Suggestion[] = useMemo(() => {
    const v = value.trim();
    if (!v) return history.slice(0, 8).map((h) => ({ value: h, label: "recent", kind: "history" as const }));
    const out: Suggestion[] = [...moduleSuggestions(v)];
    if (v.includes(" ")) out.push(...functionSuggestions(value));
    const hits = (search.data as Envelope<SearchHit[]> | undefined)?.data ?? [];
    for (const h of hits.slice(0, 8)) {
      out.push({ value: h.symbol, label: `${h.name ?? ""}`, kind: "security", hint: `${h.type} · ${h.exchange}${h.sector ? " · " + h.sector : ""}` });
    }
    for (const h of history.filter((x) => x.toUpperCase().startsWith(v.toUpperCase())).slice(0, 3)) {
      if (!out.some((o) => o.value === h)) out.push({ value: h, label: "recent", kind: "history" });
    }
    return out.slice(0, 14);
  }, [value, search.data, history]);

  useEffect(() => {
    setSel(0);
    navigated.current = false;
  }, [value]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        input.current?.focus();
        input.current?.select();
      } else if (!typing && (e.key === "/" || e.key === "`")) {
        e.preventDefault();
        input.current?.focus();
      } else if (!typing && /^[a-zA-Z]$/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey) {
        // Keyboard-first: start typing anywhere to enter a command
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const execute = (raw: string) => {
    const action = parseCommand(raw);
    const res = runAction(action);
    if (action.kind !== "error") useTerminal.getState().pushHistory(raw.trim().toUpperCase());
    setMsg(res);
    setValue("");
    setOpen(false);
    setHistIdx(-1);
    input.current?.blur();
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      // typed text wins unless the user explicitly picked a suggestion with the arrows
      const s = navigated.current && suggestions[sel] ? suggestions[sel].value : value.trim() || suggestions[sel]?.value;
      if (s) execute(s);
    } else if (e.key === "Tab") {
      e.preventDefault();
      if (suggestions[sel]) setValue(suggestions[sel].value + " ");
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      if (!navigated.current) {
        navigated.current = true;
        setSel(0);
      } else setSel((x) => Math.min(x + 1, suggestions.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!value && history.length) {
        const n = Math.min(histIdx + 1, history.length - 1);
        setHistIdx(n);
        setValue(history[n]);
      } else {
        navigated.current = true;
        setSel((x) => Math.max(x - 1, 0));
      }
    } else if (e.key === "Escape") {
      setValue("");
      setOpen(false);
      input.current?.blur();
    }
  };

  return (
    <div className="relative flex items-center h-[26px] bg-[#0b0b0d] border-b border-line" data-testid="command-bar">
      <span className="h-full px-2 flex items-center bg-amber text-black font-semibold num text-xs">CMD</span>
      <input
        ref={input}
        value={value}
        onChange={(e) => { setValue(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={onKeyDown}
        spellCheck={false}
        aria-label="Command line"
        placeholder="Type a ticker (AAPL, MC FP, BTC-USD), a function (AAPL FA, NVDA DCF) or a module (MARKET, ECO, NEWS, PORT, HELP)…  Ctrl+K"
        className="cmd-input flex-1 bg-transparent outline-none px-2 num text-[13px] text-amber uppercase placeholder:normal-case placeholder:text-mute placeholder:font-sans placeholder:text-xs"
      />
      <span className="text-2xs text-mute pr-2 hidden md:block"><span className="kbd">↵</span> GO <span className="kbd">TAB</span> complete <span className="kbd">↑↓</span> select</span>
      {msg && (
        <span className={`text-xs pr-3 truncate max-w-[40%] ${msg.err ? "text-down" : "text-dim"}`} title={msg.text}>{msg.text}</span>
      )}
      {open && suggestions.length > 0 && (
        <div className="absolute left-[38px] top-[25px] z-50 w-[620px] max-w-[90vw] bg-[#0c0d10] border border-line2 shadow-2xl" role="listbox">
          {suggestions.map((s, i) => (
            <div key={s.kind + s.value + i} role="option" aria-selected={i === sel}
              className={`flex items-center gap-2 px-2 h-[20px] cursor-pointer text-xs ${i === sel ? "bg-[#2a1d08]" : "hover:bg-head"}`}
              onMouseDown={(e) => { e.preventDefault(); execute(s.value); }}>
              <span className={`w-[64px] text-2xs uppercase ${s.kind === "security" ? "text-cyan" : s.kind === "module" ? "text-amber" : s.kind === "function" ? "text-violet" : "text-mute"}`}>{s.kind}</span>
              <span className="num text-fg w-[140px] truncate">{s.value}</span>
              <span className="text-dim truncate flex-1">{s.label}</span>
              {s.hint && <span className="text-mute text-2xs truncate max-w-[200px]">{s.hint}</span>}
            </div>
          ))}
          {search.isFetching && <div className="px-2 text-2xs text-mute">searching…</div>}
        </div>
      )}
    </div>
  );
}
