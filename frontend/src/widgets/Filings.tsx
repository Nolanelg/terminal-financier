import { useState } from "react";
import type { WidgetProps } from "./registry";
import { useEnv } from "@/lib/hooks";
import { usePanelSymbol } from "@/state/store";
import { useReportProv } from "@/components/shell/Panel";
import { ErrorState, Loading } from "@/components/ui/States";
import { enc } from "@/lib/api";

interface Filing { form: string; filed: string; period: string; description: string; url: string }
interface Sub { name: string; cik: number; sic_description: string; fiscal_year_end: string; filings: Filing[] }

const FORMS = ["ALL", "10-K", "10-Q", "8-K", "20-F", "DEF 14A", "4"];

export default function Filings({ panel }: WidgetProps) {
  const [symbol] = usePanelSymbol(panel);
  const [form, setForm] = useState("ALL");
  const q = useEnv<Sub>(`/api/equity/${enc(symbol)}/sec/filings`, { retry: 0 });
  useReportProv(q.data);
  if (q.isLoading) return <Loading />;
  if (q.isError) return <ErrorState error={q.error} />;
  const d = q.data!.data;
  const rows = d.filings.filter((f) => form === "ALL" || f.form.startsWith(form));
  return (
    <div className="flex flex-col h-full">
      <div className="toolbar">
        <select className="inp" value={form} onChange={(e) => setForm(e.target.value)}>{FORMS.map((f) => <option key={f}>{f}</option>)}</select>
        <span className="text-2xs text-dim truncate">{d.name} · CIK {d.cik} · {d.sic_description} · FY end {d.fiscal_year_end}</span>
      </div>
      <div className="flex-1 overflow-auto">
        <table className="dt"><thead><tr><th className="l">Form</th><th className="l">Filed</th><th className="l">Period</th><th className="l">Document</th></tr></thead>
          <tbody>{rows.map((f) => (
            <tr key={f.url}><td className="l text-amber num">{f.form}</td><td className="l num">{f.filed}</td><td className="l num text-dim">{f.period}</td>
              <td className="l"><a className="text-cyan hover:underline" href={f.url} target="_blank" rel="noreferrer">{f.description || "Open on sec.gov"} ↗</a></td></tr>
          ))}</tbody></table>
      </div>
    </div>
  );
}
