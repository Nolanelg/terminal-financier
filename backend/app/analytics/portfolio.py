"""Pure portfolio accounting (no I/O; unit-tested).

* Cost basis: weighted-average cost per instrument, in the instrument's currency.
  A SELL reduces the cost basis pro-rata and books a realised P&L.
* Cost basis in base currency: same method, each BUY converted at the FX rate of its own date.
* Fees are added to the cost of BUYs and deducted from SELL proceeds.
* DIVIDEND rows: ``price`` holds the total cash amount received (quantity ignored).
* Performance: daily time-weighted return (TWR) - external flows (net purchases) are
  neutralised:  r_t = (V_t + D_t - F_t) / V_{t-1} - 1, where F_t = purchases - sales
  and D_t = dividends received on day t, all in base currency.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

TX_TYPES = {"BUY", "SELL", "DIVIDEND", "DEPOSIT", "WITHDRAWAL", "FEE"}


@dataclass
class Position:
    symbol: str
    currency: str
    quantity: float = 0.0
    cost: float = 0.0  # total remaining cost basis (instrument currency)
    cost_base: float = 0.0  # same in the portfolio's base currency (only filled when ``fx_on`` is given)
    realized: float = 0.0
    dividends: float = 0.0
    fees: float = 0.0
    first_date: str | None = None
    asset_class: str | None = None
    lots: list = field(default_factory=list)

    @property
    def avg_cost(self) -> float | None:
        return self.cost / self.quantity if self.quantity > 1e-12 else None


def build_positions(txs: list[dict], fx_on: Callable[[str, str], float | None] | None = None,
                    ) -> tuple[dict[str, Position], dict[str, float], list[str]]:
    """Return (positions, cash_by_currency, warnings). Transactions are processed in date order.
    ``fx_on``: (currency, day) -> rate to base, needed for ``Position.cost_base``."""
    pos: dict[str, Position] = {}
    cash: dict[str, float] = {}
    warnings: list[str] = []
    for t in sorted(txs, key=lambda x: (x["date"], x.get("id") or 0)):
        typ = t["type"].upper()
        cur = (t.get("currency") or "USD").upper()
        qty, px, fee = float(t.get("quantity") or 0), float(t.get("price") or 0), float(t.get("fees") or 0)
        sym = (t.get("symbol") or "").upper()
        if typ in ("BUY", "SELL", "DIVIDEND"):
            p = pos.get(sym)
            if p is None:
                p = pos[sym] = Position(sym, cur, first_date=t["date"], asset_class=t.get("asset_class"))
        if typ == "BUY":
            p.quantity += qty
            p.cost += qty * px + fee
            if fx_on:
                p.cost_base += (qty * px + fee) * (fx_on(cur, t["date"]) or 0)
            p.fees += fee
            cash[cur] = cash.get(cur, 0) - qty * px - fee
        elif typ == "SELL":
            if qty > p.quantity + 1e-9:
                warnings.append(f"{t['date']} SELL {qty} {sym} exceeds holding {p.quantity:g} - capped")
                qty = p.quantity
            if p.quantity > 0:
                avg = p.cost / p.quantity
                p.realized += qty * (px - avg) - fee
                p.cost -= avg * qty
                p.cost_base -= p.cost_base * qty / p.quantity
                p.quantity -= qty
                if p.quantity < 1e-9:
                    p.quantity, p.cost, p.cost_base = 0.0, 0.0, 0.0
            p.fees += fee
            cash[cur] = cash.get(cur, 0) + qty * px - fee
        elif typ == "DIVIDEND":
            p.dividends += px
            cash[cur] = cash.get(cur, 0) + px - fee
        elif typ == "DEPOSIT":
            cash[cur] = cash.get(cur, 0) + px
        elif typ == "WITHDRAWAL":
            cash[cur] = cash.get(cur, 0) - px
        elif typ == "FEE":
            cash[cur] = cash.get(cur, 0) - px
    return pos, cash, warnings


def holdings_on(txs: list[dict], day: str) -> dict[str, float]:
    q: dict[str, float] = {}
    for t in txs:
        if t["date"] > day:
            continue
        s = (t.get("symbol") or "").upper()
        if t["type"] == "BUY":
            q[s] = q.get(s, 0) + float(t["quantity"])
        elif t["type"] == "SELL":
            q[s] = max(q.get(s, 0) - float(t["quantity"]), 0.0)
    return {k: v for k, v in q.items() if v > 1e-12}


def twr_series(
    days: list[str],
    prices: dict[str, dict[str, float]],  # symbol -> {day: price in base ccy}
    txs: list[dict],
    fx_on: callable,  # (currency, day) -> rate to base
) -> dict:
    """Daily portfolio value & TWR index (base currency). Missing prices carry forward the last known."""
    import bisect

    flows: dict[str, float] = {}
    divs: dict[str, float] = {}
    for t in txs:
        # a transaction dated on a non-trading day takes effect on the next valuation day: its flow must be
        # booked on that same day, otherwise the position appears without its cash flow (fake return).
        i = bisect.bisect_left(days, t["date"])
        if i >= len(days):
            continue
        d = days[i]
        rate = fx_on((t.get("currency") or "USD").upper(), t["date"]) or 0
        amt = float(t.get("quantity") or 0) * float(t.get("price") or 0)
        if t["type"] == "BUY":
            flows[d] = flows.get(d, 0) + (amt + float(t.get("fees") or 0)) * rate
        elif t["type"] == "SELL":
            flows[d] = flows.get(d, 0) - (amt - float(t.get("fees") or 0)) * rate
        elif t["type"] == "DIVIDEND":
            divs[d] = divs.get(d, 0) + float(t.get("price") or 0) * rate
    sorted_tx = sorted(txs, key=lambda x: x["date"])
    last_px: dict[str, float] = {}
    values, index, rets = [], [], []
    prev_v = None
    idx = 100.0
    qty: dict[str, float] = {}
    ti = 0
    for d in days:
        while ti < len(sorted_tx) and sorted_tx[ti]["date"] <= d:
            t = sorted_tx[ti]
            s = (t.get("symbol") or "").upper()
            if t["type"] == "BUY":
                qty[s] = qty.get(s, 0) + float(t["quantity"])
            elif t["type"] == "SELL":
                qty[s] = max(qty.get(s, 0) - float(t["quantity"]), 0)
            ti += 1
        v = 0.0
        for s, q in qty.items():
            p = prices.get(s, {}).get(d)
            if p is not None:
                last_px[s] = p
            p = last_px.get(s)
            if p is not None and q > 0:
                v += q * p
        f = flows.get(d, 0.0)
        dv = divs.get(d, 0.0)
        if prev_v and prev_v > 0:
            r = (v + dv - f) / prev_v - 1
            idx *= 1 + r
            rets.append(r)
        values.append(v)
        index.append(idx)  # an empty portfolio keeps its last level
        prev_v = v
    return {"days": days, "values": values, "index": index, "returns": rets}


def risk_sample(days: list[str], index: list[float], bench: list[float | None] | None, crypto_only: bool,
                ) -> tuple[list[float], list[float], int]:
    """Last year of (index, benchmark) on the days used for volatility / Sharpe / beta, and the number of
    periods per year: every calendar day (365) for crypto only, Monday-Friday (252) otherwise."""
    periods = 365 if crypto_only else 252
    keep = [i for i, d in enumerate(days) if crypto_only or date.fromisoformat(d).weekday() < 5][-(periods + 1):]
    return [index[i] for i in keep], [bench[i] for i in keep if bench[i]] if bench else [], periods


CSV_COLUMNS = ["date", "symbol", "type", "quantity", "price", "fees", "currency", "note"]


def parse_csv(text: str) -> tuple[list[dict], list[str]]:
    """Parse a transactions CSV. Required: date (YYYY-MM-DD), type, price; symbol & quantity for trades."""
    rows, errors = [], []
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        return [], ["empty file"]
    fields = {f.strip().lower(): f for f in reader.fieldnames if f}
    missing = [c for c in ("date", "type", "price") if c not in fields]
    if missing:
        return [], [f"missing column(s): {', '.join(missing)} (expected {', '.join(CSV_COLUMNS)})"]
    for n, raw in enumerate(reader, start=2):
        r = {k: (raw.get(orig) or "").strip() for k, orig in fields.items()}
        try:
            d = date.fromisoformat(r["date"][:10]).isoformat()
            typ = r["type"].upper()
            if typ not in TX_TYPES:
                raise ValueError(f"type must be one of {sorted(TX_TYPES)}")
            num = lambda k: float(r.get(k).replace(",", ".")) if r.get(k) else 0.0  # noqa: E731
            row = {"date": d, "type": typ, "symbol": r.get("symbol", "").upper(), "quantity": num("quantity"),
                   "price": num("price"), "fees": num("fees"), "currency": (r.get("currency") or "USD").upper(),
                   "note": r.get("note") or None}
            if typ in ("BUY", "SELL") and (not row["symbol"] or row["quantity"] <= 0 or row["price"] < 0):
                raise ValueError("BUY/SELL need symbol, quantity > 0 and price >= 0")
            if typ == "DIVIDEND" and not row["symbol"]:
                raise ValueError("DIVIDEND needs a symbol")
            rows.append(row)
        except (ValueError, KeyError, AttributeError) as exc:
            errors.append(f"line {n}: {exc}")
    return rows, errors
