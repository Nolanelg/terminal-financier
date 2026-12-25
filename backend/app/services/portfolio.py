"""Portfolio manager service: storage (SQLite), valuation, allocation, performance & risk analytics."""
from __future__ import annotations

import asyncio
import bisect
import time
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException

from app.analytics import perf
from app.analytics import portfolio as pa
from app.analytics import var
from app.core.db import get_db
from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.services.base import apply_meta, cached
from app.services.market import get_history, get_quotes

ASSET_CLASS = {"EQUITY": "Equity", "ETF": "ETF", "MUTUALFUND": "Fund", "CRYPTOCURRENCY": "Crypto",
               "CURRENCY": "FX", "FUTURE": "Commodity future", "INDEX": "Index", "BOND": "Bond"}


# ---------------------------------------------------------------------------- CRUD
def list_portfolios() -> list[dict]:
    db = get_db()
    rows = db.query("SELECT p.*, (SELECT COUNT(*) FROM transactions t WHERE t.portfolio_id=p.id) AS n_tx "
                    "FROM portfolios p ORDER BY p.id")
    return rows


def create_portfolio(name: str, base_currency: str = "EUR", benchmark: str = "URTH") -> dict:
    db = get_db()
    try:
        pid = db.execute("INSERT INTO portfolios(name, base_currency, benchmark) VALUES(?,?,?)",
                         (name.strip(), base_currency.upper(), benchmark.strip()))
    except Exception as exc:
        raise HTTPException(409, f"cannot create portfolio: {exc}")
    return db.one("SELECT * FROM portfolios WHERE id=?", (pid,))


def update_portfolio(pid: int, fields: dict) -> dict:
    db = get_db()
    _get(pid)
    for k in ("name", "base_currency", "benchmark"):
        if fields.get(k):
            db.execute(f"UPDATE portfolios SET {k}=? WHERE id=?", (fields[k], pid))
    return _get(pid)


def delete_portfolio(pid: int) -> None:
    get_db().execute("DELETE FROM portfolios WHERE id=?", (pid,))


def _get(pid: int) -> dict:
    p = get_db().one("SELECT * FROM portfolios WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, "portfolio not found")
    return p


def transactions(pid: int) -> list[dict]:
    _get(pid)
    return get_db().query("SELECT * FROM transactions WHERE portfolio_id=? ORDER BY date, id", (pid,))


def add_transactions(pid: int, rows: list[dict]) -> int:
    _get(pid)
    db = get_db()
    with db.tx() as c:
        for r in rows:
            typ = r["type"].upper()
            if typ not in pa.TX_TYPES:
                raise HTTPException(400, f"invalid type {typ}")
            date.fromisoformat(r["date"][:10])
            c.execute("INSERT INTO transactions(portfolio_id,date,symbol,type,quantity,price,fees,currency,"
                      "asset_class,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (pid, r["date"][:10], (r.get("symbol") or "").upper(), typ, float(r.get("quantity") or 0),
                       float(r.get("price") or 0), float(r.get("fees") or 0), (r.get("currency") or "USD").upper(),
                       r.get("asset_class"), r.get("note")))
    return len(rows)


def delete_transaction(pid: int, tx_id: int) -> None:
    get_db().execute("DELETE FROM transactions WHERE id=? AND portfolio_id=?", (tx_id, pid))


def export_csv(pid: int) -> str:
    import csv
    import io

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(pa.CSV_COLUMNS)
    for t in transactions(pid):
        w.writerow([t["date"], t["symbol"], t["type"], t["quantity"], t["price"], t["fees"], t["currency"],
                    t["note"] or ""])
    return buf.getvalue()


# ---------------------------------------------------------------------------- FX
def fx_symbol(cur: str, base: str) -> str | None:
    if cur == base:
        return None
    return f"{cur}{base}=X"


class FxTable:
    """Historical daily FX rates (cur -> base) with on-or-before lookup."""

    def __init__(self, base: str):
        self.base = base
        self.series: dict[str, tuple[list[str], list[float]]] = {}
        self.spot: dict[str, float] = {}

    async def load(self, currencies: set[str]) -> list[str]:
        errors = []
        for cur in currencies:
            sym = fx_symbol(cur, self.base)
            if not sym:
                continue
            try:
                h, _ = await get_history(sym, "10y", "1d")
                days = [datetime.fromtimestamp(b["t"], tz=timezone.utc).date().isoformat() for b in h["bars"]]
                self.series[cur] = (days, [b["c"] for b in h["bars"]])
                self.spot[cur] = h.get("price") or (h["bars"][-1]["c"] if h["bars"] else None)
            except Exception as exc:
                errors.append(f"FX {sym}: {exc}")
        return errors

    def on(self, cur: str, day: str) -> float | None:
        cur = cur.upper()
        if cur == self.base:
            return 1.0
        s = self.series.get(cur)
        if not s:
            return None
        i = bisect.bisect_right(s[0], day) - 1
        return s[1][max(i, 0)]

    def now(self, cur: str) -> float | None:
        cur = cur.upper()
        return 1.0 if cur == self.base else self.spot.get(cur)


def _quote_ccy_adjust(cur: str | None, price: float | None) -> tuple[str | None, float | None]:
    """London quotes in pence (GBp) -> convert to GBP."""
    if cur == "GBp" and price is not None:
        return "GBP", price / 100
    if cur == "ZAc" and price is not None:
        return "ZAR", price / 100
    return cur, price


# ---------------------------------------------------------------------------- valuation
async def _profiles(symbols: list[str]) -> dict[str, dict]:
    from app.providers import yahoo

    async def one(s):
        try:
            d, _ = await cached(f"yprof:{s}", 24 * 3600, lambda: yahoo.quote_summary(s, ["assetProfile", "quoteType"]))
            ap = d.get("assetProfile") or {}
            return s, {"sector": ap.get("sector"), "country": ap.get("country"),
                       "type": (d.get("quoteType") or {}).get("quoteType")}
        except Exception:
            return s, {}

    return dict(await asyncio.gather(*(one(s) for s in symbols)))


async def valuation(pid: int) -> dict:
    port = _get(pid)
    base = port["base_currency"]
    txs = transactions(pid)
    positions, cash, warnings = pa.build_positions(txs)
    open_syms = [s for s, p in positions.items() if p.quantity > 0]
    errors: list[str] = list(warnings)
    qmap, qmeta = {}, {}
    if open_syms:
        try:
            qmap, qmeta = await get_quotes(open_syms)
        except Exception as exc:
            errors.append(f"quotes: {exc}")
    fx = FxTable(base)
    ccys = {p.currency for p in positions.values()} | set(cash)
    ccys |= {_quote_ccy_adjust(q.get("currency"), 0)[0] for q in qmap.values() if q.get("currency")}
    errors += await fx.load({c for c in ccys if c})
    positions, _, _ = pa.build_positions(txs, fx.on)  # again, now that FX rates allow the cost in base currency
    profiles = await _profiles(open_syms)
    rows = []
    total_mv = 0.0
    total_cost_base = 0.0
    for s, p in positions.items():
        q = qmap.get(s) or {}
        qcur, price = _quote_ccy_adjust(q.get("currency"), q.get("price"))
        if qcur and qcur != p.currency and p.quantity > 0:
            errors.append(f"{s}: transactions in {p.currency} but quote in {qcur}; market value converted from {qcur}")
        rate_now = fx.now(qcur or p.currency)
        mv_local = p.quantity * price if price is not None else None
        mv_base = mv_local * rate_now if mv_local is not None and rate_now else None
        cost_base = p.cost_base
        prof = profiles.get(s, {})
        typ = q.get("type") or prof.get("type")
        row = {
            "symbol": s, "name": q.get("name") or s, "currency": p.currency, "quote_currency": qcur,
            "quantity": p.quantity, "avg_cost": p.avg_cost, "price": price,
            "change_pct": q.get("change_pct"), "market_value": mv_local, "market_value_base": mv_base,
            "cost_base": cost_base,
            "unrealized": (mv_local - p.cost) if mv_local is not None else None,
            "unrealized_pct": perf.pct(mv_local, p.cost) if mv_local is not None and p.cost else None,
            "unrealized_base": (mv_base - cost_base) if mv_base is not None and p.quantity > 0 else None,
            "realized": p.realized, "dividends": p.dividends, "fees": p.fees,
            "asset_class": p.asset_class or ASSET_CLASS.get(typ or "", typ or "Other"),
            "sector": prof.get("sector") or ("Diversified (fund)" if typ in ("ETF", "MUTUALFUND") else
                                             "n/a" if typ in ("CRYPTOCURRENCY", "FUTURE", "CURRENCY") else None),
            "country": prof.get("country") or ("Diversified (fund)" if typ in ("ETF", "MUTUALFUND") else None),
            "delay_minutes": q.get("delay_minutes"), "market_time": q.get("market_time"),
            "price_source": q.get("price_source"),
            "day_pnl_base": (mv_base * (q.get("change_pct") or 0) / (100 + (q.get("change_pct") or 0)))
            if mv_base is not None and q.get("change_pct") is not None else None,
            "open": p.quantity > 0,
        }
        if p.quantity > 0 and mv_base is not None:
            total_mv += mv_base
            total_cost_base += cost_base
        if p.quantity > 0 and price is None:
            errors.append(f"{s}: no live price - excluded from totals")
        rows.append(row)
    cash_base = sum(v * (fx.now(c) or 0) for c, v in cash.items())
    for r in rows:
        r["weight"] = (r["market_value_base"] / total_mv * 100) if r["open"] and r["market_value_base"] and total_mv \
            else 0.0

    def group(key):
        g: dict[str, float] = {}
        for r in rows:
            if r["open"] and r["market_value_base"]:
                k = r.get(key) or "Unclassified"
                g[k] = g.get(k, 0) + r["market_value_base"]
        return [{"name": k, "value": v, "weight": v / total_mv * 100 if total_mv else 0} for k, v in
                sorted(g.items(), key=lambda kv: -kv[1])]

    realized_base = sum(r["realized"] * (fx.now(r["currency"]) or 0) for r in rows)
    dividends_base = sum(r["dividends"] * (fx.now(r["currency"]) or 0) for r in rows)
    weights = [r["weight"] / 100 for r in rows if r["open"]]
    summary = {
        "base_currency": base, "market_value": total_mv, "cost": total_cost_base,
        "unrealized": total_mv - total_cost_base, "unrealized_pct": perf.pct(total_mv, total_cost_base),
        "realized": realized_base, "dividends": dividends_base,
        "total_pnl": total_mv - total_cost_base + realized_base + dividends_base,
        "day_pnl": sum(r["day_pnl_base"] or 0 for r in rows if r["open"]),
        "cash": cash_base, "cash_by_currency": cash,
        "cash_tracked": any(t["type"] in ("DEPOSIT", "WITHDRAWAL") for t in txs),
        "n_positions": sum(1 for r in rows if r["open"]), "hhi": pa_hhi(weights),
        "top_weight": max(weights) * 100 if weights else None,
    }
    data = {"portfolio": port, "summary": summary, "positions": sorted(rows, key=lambda r: -(r["market_value_base"]
                                                                                            or 0)),
            "allocation": {"asset_class": group("asset_class"), "sector": group("sector"),
                           "country": group("country"), "currency": group("quote_currency")}}
    p = Provenance(source="Your transactions + Yahoo Finance prices & FX", source_id="yahoo",
                   timeliness=Timeliness.DELAYED, currency=base,
                   note="Average-cost method. Cost in base currency uses the FX rate of each purchase date; market "
                        "value uses the latest FX. Cash is implied from recorded deposits/withdrawals/trades.",
                   status=Status.PARTIAL if errors else Status.OK)
    if qmeta.get("from_history"):
        apply_meta(p, qmeta)
    return envelope(data, p, errors)


def pa_hhi(weights: list[float]) -> float | None:
    return perf.hhi(weights) if weights else None


def _now() -> float:
    return time.time()


def _session_closes(h: dict) -> dict[int, float]:
    """Close of each finished session (days since 1970, date of the exchange): today's may still be running."""
    off = h.get("utc_offset") or 0
    today = perf.session_days([{"t": int(_now())}], off)[0]
    return {d: b["c"] for d, b in zip(perf.session_days(h["bars"], off), h["bars"]) if d < today and b["c"] > 0}


def _iso(day: int) -> str:
    return datetime.fromtimestamp(day * 86400, tz=timezone.utc).date().isoformat()


async def value_at_risk(pid: int) -> dict:
    """Possible 1-day loss: today's positions put through the daily moves of the last 2 years."""
    val = (await valuation(pid))["data"]
    base = val["portfolio"]["base_currency"]
    rows = {r["symbol"]: r for r in val["positions"] if r["open"]}

    async def hist(symbol: str) -> dict | None:
        try:
            return (await get_history(symbol, "2y", "1d"))[0]
        except Exception:
            return None

    hists = dict(zip(rows, await asyncio.gather(*(hist(s) for s in rows))))
    ccy = {s: _quote_ccy_adjust(h.get("currency") or rows[s]["quote_currency"], 0)[0] for s, h in hists.items() if h}
    pairs = {c: fx_symbol(c, base) for c in set(ccy.values()) if c and c != base}
    rates = dict(zip(pairs, await asyncio.gather(*(hist(p) for p in pairs.values()))))

    prices: dict[str, dict[int, float]] = {}
    left: list[dict] = []
    for s, r in rows.items():
        why, closes = None, _session_closes(hists[s]) if hists[s] else {}
        cur = ccy.get(s)
        if not r["market_value_base"]:
            why = "no current price" if r["price"] is None else f"no {r['quote_currency']}/{base} exchange rate"
        elif not closes:
            why = "no price history"
        elif cur != base and not rates.get(cur):
            why = f"no {cur}/{base} exchange rate"
        else:
            closes = var.in_base(closes, _session_closes(rates[cur]) if cur != base else None)
            if len(closes) <= var.MIN_RETURNS:
                why = f"only {len(closes)} sessions of history, {var.MIN_RETURNS + 1} needed"
            elif max(closes) * 86400 < _now() - 15 * 86400:
                why = f"history stops on {_iso(max(closes))}"
        if why:
            left.append({"symbol": s, "value": r["market_value_base"] or r["cost_base"] or None, "reason": why})
        else:
            prices[s] = closes
    kept = sum(rows[s]["market_value_base"] for s in prices)
    total = kept + sum(x["value"] or 0 for x in left)
    for x in left:
        value = x.pop("value")
        x["weight"] = value / total * 100 if value else None
    too_much = any(x["weight"] is None for x in left) or sum(x["weight"] or 0 for x in left) > var.MAX_LEFT_OUT * 100

    reason, days, rets = None, [], []
    if not rows:
        reason = "No open position."
    elif too_much:
        names = "; ".join(f"{x['symbol']} ({'unknown value' if x['weight'] is None else format(x['weight'], '.1f') + '%'}"
                          f"): {x['reason']}" for x in left)
        reason = f"{names}. No figure is given when more than {var.MAX_LEFT_OUT:.0%} of the portfolio is missing."
    else:
        weights = {s: rows[s]["market_value_base"] / kept for s in prices}
        days, rets = var.portfolio_returns(prices, weights)
        if len(rets) < var.MIN_RETURNS:
            reason = f"only {len(rets)} daily returns common to all positions, {var.MIN_RETURNS} needed."
    levels = []
    for level in var.LEVELS if reason is None else ():
        t = var.tail(rets, level)
        levels.append({"level": level, "days_beyond": t["days_beyond"], "var_pct": t["var"] * 100,
                       "var_amount": t["var"] * kept, "beyond_pct": t["beyond"] * 100, "beyond_amount": t["beyond"] * kept})
    data = {"portfolio_id": pid, "available": reason is None, "reason": reason, "base_currency": base, "value": kept,
            "returns": len(rets), "first": _iso(days[0]) if days else None, "last": _iso(days[-1]) if days else None,
            "levels": levels, "left_out": left}
    p = Provenance(source="Computed by the terminal from your positions and Yahoo Finance daily closes & FX",
                   source_id="yahoo", timeliness=Timeliness.EOD, currency=base, frequency="D",
                   as_of=datetime.fromtimestamp(days[-1] * 86400, tz=timezone.utc) if days else None,
                   note="Historical simulation: past daily returns with the current weights, in the base currency. Price "
                        "only, cash excluded, today's session excluded. Not the maximum loss.",
                   status=Status.UNAVAILABLE if reason else Status.PARTIAL if left else Status.OK)
    return envelope(data, p, [])


async def analytics(pid: int, years: int = 3) -> dict:
    port = _get(pid)
    base = port["base_currency"]
    txs = transactions(pid)
    trade_syms = sorted({t["symbol"].upper() for t in txs if t["type"] in ("BUY", "SELL")})
    if not trade_syms:
        return envelope({"empty": True}, Provenance(source="Your transactions", source_id="yahoo",
                                                    status=Status.UNAVAILABLE, note="No trades recorded yet."))
    errors: list[str] = []
    hists = await asyncio.gather(*(get_history(s, "10y" if years > 2 else "5y", "1d") for s in trade_syms),
                                 return_exceptions=True)
    fx = FxTable(base)
    prices: dict[str, dict[str, float]] = {}
    ccy_of: dict[str, str] = {}
    crypto: set[str] = set()
    for s, h in zip(trade_syms, hists):
        if isinstance(h, BaseException):
            errors.append(f"{s}: {h}")
            continue
        ccy_of[s] = h[0].get("currency") or "USD"
        if h[0].get("instrument_type") == "CRYPTOCURRENCY":
            crypto.add(s)
    errors += await fx.load({_quote_ccy_adjust(c, 0)[0] for c in ccy_of.values()} |
                            {t["currency"] for t in txs})
    for s, h in zip(trade_syms, hists):
        if isinstance(h, BaseException):
            continue
        cur, _ = _quote_ccy_adjust(ccy_of[s], 1)
        div = 100 if ccy_of[s] in ("GBp", "ZAc") else 1
        series = {}
        for b in h[0]["bars"]:
            d = datetime.fromtimestamp(b["t"], tz=timezone.utc).date().isoformat()
            r = fx.on(cur, d)
            if r:
                series[d] = b["c"] / div * r
        prices[s] = series
    start = min(t["date"] for t in txs)
    all_days = sorted({d for s in prices.values() for d in s if d >= start})
    res = pa.twr_series(all_days, prices, txs, lambda c, d: fx.on(c, d))
    idx = res["index"]
    # benchmark
    bench = port["benchmark"]
    bench_series = None
    try:
        bh, _ = await get_history(bench, "10y", "1d")
        bcur, _ = _quote_ccy_adjust(bh.get("currency") or base, 1)
        bdiv = 100 if bh.get("currency") in ("GBp", "ZAc") else 1
        await fx.load({bcur})
        bmap = {datetime.fromtimestamp(b["t"], tz=timezone.utc).date().isoformat(): b["c"] / bdiv * (fx.on(bcur,
                datetime.fromtimestamp(b["t"], tz=timezone.utc).date().isoformat()) or 0) for b in bh["bars"]}
        last, bvals = None, []
        for d in all_days:
            last = bmap.get(d, last)
            bvals.append(last)
        if bvals and bvals[0]:
            first = next(v for v in bvals if v)
            bench_series = [v / first * 100 if v else None for v in bvals]
    except Exception as exc:
        errors.append(f"benchmark {bench}: {exc}")
    # correlation of current holdings (1y)
    positions, _, _ = pa.build_positions(txs)
    open_syms = [s for s, p in positions.items() if p.quantity > 0 and s in prices]
    corr = {"names": [], "matrix": []}
    if len(open_syms) >= 2:
        bars = {s: [{"t": int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp()), "c": v}
                    for d, v in sorted(prices[s].items())][-260:] for s in open_syms}
        _, aligned = perf.align_series(bars)
        corr = perf.correlation_matrix(aligned)
    # contribution: P&L per position in base ccy
    val = await valuation(pid)
    contrib = []
    total_pnl = val["data"]["summary"]["total_pnl"] or 0
    for r in val["data"]["positions"]:
        pnl = (r["unrealized_base"] or 0) + (r["realized"] + r["dividends"]) * (fx.now(r["currency"]) or 0)
        contrib.append({"symbol": r["symbol"], "pnl": pnl, "share": pnl / total_pnl * 100 if total_pnl else None})
    rets = res["returns"]
    # what the portfolio held over the last year decides between trading days and calendar days
    since = (date.fromisoformat(all_days[-1]) - timedelta(days=365)).isoformat() if all_days else start
    held = set(pa.holdings_on(txs, since)) | {t["symbol"].upper() for t in txs
                                              if t["type"] == "BUY" and t["date"] > since}
    crypto_only = (held or set(trade_syms)) <= crypto
    risk_idx, risk_bench, periods = pa.risk_sample(all_days, idx, bench_series, crypto_only)
    risk = {
        "twr_total": idx[-1] - 100 if idx else None,
        "twr_annualized": ((idx[-1] / 100) ** (365 / max((date.fromisoformat(all_days[-1]) -
                                                         date.fromisoformat(all_days[0])).days, 1)) - 1) * 100
        if len(idx) > 1 else None,
        "volatility": perf.annualized_vol(risk_idx, periods),
        "max_drawdown": perf.max_drawdown(idx)["max_drawdown"],
        "sharpe_rf0": perf.sharpe(risk_idx, periods=periods),
        "beta": perf.beta(risk_idx, risk_bench) if risk_bench else None,
        "benchmark_total": bench_series[-1] - 100 if bench_series and bench_series[-1] else None,
        "best_day": max(rets) * 100 if rets else None, "worst_day": min(rets) * 100 if rets else None,
    }
    step = max(1, len(all_days) // 600)
    data = {
        "days": all_days[::step], "value": res["values"][::step], "index": idx[::step],
        "benchmark": bench_series[::step] if bench_series else None, "benchmark_symbol": bench,
        "drawdown": perf.drawdown_series(idx)[::step], "risk": risk, "correlation": corr,
        "contribution": sorted(contrib, key=lambda c: -abs(c["pnl"])),
    }
    sample = ("the last 365 calendar days, annualised over 365 days (crypto only)" if crypto_only else
              "the last 252 weekdays (Monday-Friday), annualised over 252 days")
    p = Provenance(source="Computed by the terminal from your transactions and Yahoo Finance daily closes",
                   source_id="yahoo", timeliness=Timeliness.EOD, currency=base, frequency="D",
                   note="Time-weighted return neutralises deposits/purchases. Volatility, Sharpe (rf=0) and beta use "
                        f"the TWR index on {sample}. Benchmark converted to base currency, price return.",
                   status=Status.PARTIAL if errors else Status.OK)
    return envelope(data, p, errors)
