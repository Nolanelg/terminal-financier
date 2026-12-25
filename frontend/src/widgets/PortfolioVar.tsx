import { useEnv } from "@/lib/hooks";
import { ErrorState, Loading } from "@/components/ui/States";
import { fmt, pct } from "@/lib/format";

interface Level { level: number; var_pct: number; var_amount: number; beyond_pct: number; beyond_amount: number; days_beyond: number }
interface Var {
  portfolio_id: number; available: boolean; reason: string | null; base_currency: string; value: number; returns: number; first: string | null; last: string | null;
  levels: Level[]; left_out: { symbol: string; weight: number | null; reason: string }[];
}

/** Historical 1-day VaR, computed by the server from the current positions. */
export function ValueAtRisk({ pid }: { pid: number }) {
  const q = useEnv<Var>(`/api/portfolios/${pid}/var`, { refresh: 600_000 });
  const d = q.data?.data;
  return (
    <div className="p-2 text-xs border-b border-line">
      <div className="section-title">Possible 1-day loss (historical VaR)</div>
      {q.isError && !d ? <ErrorState error={q.error} /> : !d || d.portfolio_id !== pid ? <Loading label="Computing possible loss" />
        : !d.available ? <div className="text-warn py-1" role="status">Not computed. {d.reason}</div> : (<>
          <table className="dt" aria-label="Value at risk">
            <thead><tr><th className="l">Level</th><th colSpan={2} title="Loss of one day that was exceeded only on the worst 5% or 1% of the sessions">VaR, 1 day</th>
              <th colSpan={2} title="Average loss of the sessions worse than the VaR">Average loss beyond</th><th title="Sessions with a loss larger than the VaR">Worse sessions</th></tr></thead>
            <tbody>{d.levels.map((x) => (
              <tr key={x.level}><td className="l">{x.level}% (1 day in {100 / (100 - x.level)})</td>
                <td className="num down">{fmt(x.var_amount, 0)} {d.base_currency}</td><td className="num down">{pct(x.var_pct, 2, false)}</td>
                <td className="num down">{fmt(x.beyond_amount, 0)} {d.base_currency}</td><td className="num down">{pct(x.beyond_pct, 2, false)}</td>
                <td className="num">{x.days_beyond} of {d.returns}</td></tr>))}</tbody>
          </table>
          <div className="text-warn pt-1" data-testid="var-warning">This is not the maximum loss: at 95%, the loss was larger on {d.levels[0].days_beyond} sessions out of {d.returns}, and a day to come can be worse than any of them.</div>
          {d.left_out.length > 0 && <div className="text-warn" data-testid="var-left-out">Left out: {d.left_out.map((x) => `${x.symbol} (${pct(x.weight, 1, false)}): ${x.reason}`).join("; ")}.</div>}
          <div className="disclaimer" data-testid="var-note">{d.returns} daily returns, {d.first} to {d.last} (finished sessions common to all positions), applied to the current weights and converted to {d.base_currency}. Positions of {fmt(d.value, 0)} {d.base_currency}; cash is not included, nor dividends. Source: Yahoo Finance daily closes and exchange rates.</div>
        </>)}
    </div>
  );
}
