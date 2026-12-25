"""Market data service: quotes, history, monitors (indices / FX / commodities / rates), heatmaps."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from app.analytics import perf
from app.core.http import UpstreamError
from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import yahoo
from app.services import instruments as ins
from app.services.base import apply_meta, cached, ts_to_dt

YAHOO = dict(source="Yahoo Finance", source_id="yahoo", source_url="https://finance.yahoo.com")

QUOTE_TTL = 30
HIST_TTL = 30 * 60
FALLBACK_TTL = 5 * 60  # one request per symbol: ask less often than for grouped quotes
SAME_CLOSE = 5e-5  # relative: Yahoo rounds the closes of its history (FTSE MIB: to the unit)


async def get_quotes(symbols: list[str]) -> tuple[dict[str, dict], dict]:
    """Quotes by symbol. When Yahoo refuses them, each one is rebuilt from its price history
    (``price_source`` = "history", ``meta["from_history"]`` = True); a symbol that fails is left out."""
    symbols = sorted({s.upper() if not s.startswith("^") else s for s in symbols if s})
    key = "yq:" + ",".join(symbols)
    rows: list[dict] = []
    refusal: UpstreamError | None = None
    try:
        rows, meta = await cached(key, QUOTE_TTL, lambda: yahoo.quotes(symbols))
        if not meta["stale"]:
            qmap = {r["symbol"]: r for r in await asyncio.gather(*(check_previous_close(r) for r in rows))}
            # Yahoo sometimes leaves symbols out of an otherwise good answer
            left_out = [s for s in symbols if s not in qmap]
            found = await asyncio.gather(*(_quote_from_history(s) for s in left_out), return_exceptions=True)
            return qmap | {s: r[0] for s, r in zip(left_out, found) if not isinstance(r, BaseException)}, meta
    except UpstreamError as exc:
        refusal, meta = exc, {}
    qmap = {r["symbol"]: r for r in rows}  # last good quotes, if any: only for symbols without history
    res = await asyncio.gather(*(_quote_from_history(s) for s in symbols), return_exceptions=True)
    ok = {s: r for s, r in zip(symbols, res) if not isinstance(r, BaseException)}
    if not ok:
        if refusal:
            raise refusal
        return qmap, meta
    old = [s for s in qmap if s not in ok]
    metas = [m for _, m in ok.values()] + ([meta] if old else [])
    return qmap | {s: q for s, (q, _) in ok.items()}, {
        "cached": all(m["cached"] for m in metas), "stale": any(m["stale"] for m in metas),
        "stored_at": min(m["stored_at"] for m in metas), "from_history": True,
        "error": next((m["error"] for m in metas if m["error"]), None)}


async def require_quotes(groups: tuple[str, ...]) -> None:
    """UpstreamError unless Yahoo gives current quotes for all these groups (an older copy does not count).

    The quotes are asked alone, under the key the monitors use: nothing is asked twice when they then read them, and a
    refusal is not followed by one price history per symbol."""
    async def ask(group: str) -> None:
        symbols = sorted(s for s, _ in GROUPS[group]())
        rows, meta = await cached("yq:" + ",".join(symbols), QUOTE_TTL, lambda: yahoo.quotes(symbols))
        if meta["stale"] or not rows:
            raise UpstreamError(yahoo.PID, f"no current quotes ({meta['error'] or 'empty answer'})")

    await asyncio.gather(*(ask(g) for g in groups))


async def check_previous_close(q: dict) -> dict:
    """Indices only: shares are not known to be affected, would cost one request each, and markets that never really
    close (currencies, crypto, futures) have no undisputed previous close."""
    if q.get("type") != "INDEX":
        return q
    h = await _hist_safe(q["symbol"])  # same copy as the monitors: usually no extra request
    return fix_previous_close(q, h) if h else q


def fix_previous_close(q: dict, h: dict) -> dict:
    """Day change of a quote that starts from the session BEFORE the last one, computed again from the last (pure).

    Yahoo does this for some indices (Euro Stoxx 50, STOXX 600): their change covers two sessions. What counts is the
    close the change really starts from (price - change): the "previous close" field can be old while the change is
    right (Hang Seng, ASX 200). Sessions are the bars of the history, dated in the exchange's local time, so weekends
    and holidays need no calendar. In doubt the quote is returned as is: history without the day of the price, unknown
    time zone, or price equal to the last close (time stamp refreshed on a holiday, without a new session).
    """
    price, change, at, offset = q.get("price"), q.get("change"), q.get("market_time"), h.get("utc_offset")
    if price is None or change is None or at is None or offset is None:
        return q
    tz = timezone(timedelta(seconds=offset))
    closes = {datetime.fromtimestamp(b["t"], tz).date(): b["c"] for b in h["bars"]}
    today = datetime.fromtimestamp(at, tz).date()
    past = sorted(d for d in closes if d < today)[-2:]
    if today not in closes or len(past) < 2:
        return q
    before_last, last = (closes[d] for d in past)

    def same(a: float, b: float) -> bool:
        return abs(a - b) <= SAME_CLOSE * abs(b)

    start = price - change
    if same(start, last) or not same(start, before_last) or same(price, last):
        return q
    return q | {"previous_close": last, "change": price - last, "change_pct": perf.pct(price, last)}


async def _quote_from_history(symbol: str) -> tuple[dict, dict]:
    h, meta = await cached(f"yqh:{symbol}", FALLBACK_TTL, lambda: yahoo.chart(symbol, "1mo", "1d"))
    return quote_from_history(symbol, h), meta


def quote_from_history(symbol: str, h: dict) -> dict:
    """Same fields as ``yahoo.normalize_quote``, from a daily chart (pure). What a chart does not hold stays None.

    The day change compares the price with the close of the last session BEFORE the day of the price (local time
    of the exchange); the chart's own ``previous_close`` is the close before the requested range.
    """
    tz = timezone(timedelta(seconds=h.get("utc_offset") or 0))
    bars = h["bars"]
    price, at = h.get("price"), h.get("market_time")
    if price is None and bars:
        price, at = bars[-1]["c"], bars[-1]["t"]
    if price is None:
        raise UpstreamError(yahoo.PID, f"no price in the history of {symbol}")

    def day(t: int):
        return datetime.fromtimestamp(t, tz).date()

    prev = next((b["c"] for b in reversed(bars) if at and day(b["t"]) < day(at)), None)
    return yahoo.normalize_quote({}) | {
        "symbol": symbol, "name": h.get("name"), "short_name": h.get("name"), "type": h.get("instrument_type"),
        "currency": h.get("currency"), "exchange": h.get("exchange"), "timezone": h.get("timezone"),
        "price": price, "market_time": at, "previous_close": prev,
        "change": price - prev if prev else None, "change_pct": perf.pct(price, prev) if prev else None,
        "day_high": h.get("day_high"), "day_low": h.get("day_low"),
        "high_52w": h.get("fifty_two_week_high"), "low_52w": h.get("fifty_two_week_low"),
        "price_source": "history",
    }


async def get_history(symbol: str, range_: str = "2y", interval: str = "1d") -> tuple[dict, dict]:
    ttl = 60 if interval in ("1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h") else HIST_TTL
    return await cached(f"yc:{symbol}:{range_}:{interval}", ttl, lambda: yahoo.chart(symbol, range_, interval))


async def _hist_safe(symbol: str) -> dict | None:
    try:
        h, _ = await get_history(symbol, "2y", "1d")
        return h
    except Exception:
        return None


async def build_rows(items: list[tuple[str, dict]]) -> tuple[list[dict], list[str], dict]:
    """items: [(symbol, extra_fields)] -> monitor rows with live quote + period performance."""
    symbols = [s for s, _ in items]
    errors: list[str] = []
    try:
        qmap, qmeta = await get_quotes(symbols)
    except Exception as exc:
        qmap, qmeta = {}, {"cached": False, "stale": False, "stored_at": 0, "error": str(exc)}
        errors.append(f"quotes: {exc}")
    hists = await asyncio.gather(*(_hist_safe(s) for s in symbols))
    rows = []
    for (sym, extra), hist in zip(items, hists):
        q = qmap.get(sym) or {}
        bars = (hist or {}).get("bars") or []
        price = q.get("price") if q.get("price") is not None else (hist or {}).get("price")
        prev = q.get("previous_close")
        chg_pct = q.get("change_pct")
        if chg_pct is None and price is not None and len(bars) >= 2:
            prev = bars[-2]["c"]
            chg_pct = perf.pct(price, prev)
        if price is None:
            errors.append(f"{sym}: unavailable")
        rows.append({
            "symbol": sym,
            "name": extra.get("name") or q.get("name") or (hist or {}).get("name"),
            "price": price,
            "change": q.get("change") if q.get("change") is not None else (
                price - prev if price is not None and prev else None),
            "change_pct": chg_pct,
            "perf": perf.period_returns(bars, price) if bars else {},
            "spark": [round(b["c"], 6) for b in bars[-66:]],
            "currency": q.get("currency") or (hist or {}).get("currency"),
            "market_time": q.get("market_time") or (hist or {}).get("market_time"),
            "market_state": q.get("market_state"),
            "delay_minutes": q.get("delay_minutes"),
            "realtime": q.get("realtime", False),
            "price_source": q.get("price_source"),
            "exchange": q.get("exchange") or (hist or {}).get("exchange"),
            "high_52w": q.get("high_52w") or (hist or {}).get("fifty_two_week_high"),
            "low_52w": q.get("low_52w") or (hist or {}).get("fifty_two_week_low"),
            "vol_1y": perf.annualized_vol([b["c"] for b in bars[-253:]]) if len(bars) > 30 else None,
            **{k: v for k, v in extra.items() if k != "name"},
        })
        if extra.get("unit") == "%":  # a yield: moves are read in basis points, not in percent of the yield
            r = rows[-1]
            r["change_bp"] = r["change"] * 100 if r["change"] is not None else None
            r["perf_bp"] = {k: perf.yield_change_bp(price, v) for k, v in r["perf"].items()}
    return rows, errors, qmeta


def _prov(rows: list[dict], qmeta: dict, note: str | None = None, **kw) -> Provenance:
    delays = [r["delay_minutes"] for r in rows if r.get("delay_minutes") is not None]
    times = [r["market_time"] for r in rows if r.get("market_time")]

    p = Provenance(**YAHOO, timeliness=Timeliness.DELAYED, delay_minutes=max(delays) if delays else None,
                   as_of=ts_to_dt(max(times)) if times else None,
                   note=note or "Intraday quotes are delayed per exchange rules; delay shown per row. "
                                "Period returns computed from daily closes.", **kw)
    if qmeta.get("stored_at"):
        apply_meta(p, qmeta)
    if not rows or all(r["price"] is None for r in rows):
        p.status = Status.ERROR
    elif any(r["price"] is None for r in rows):
        p.status = Status.PARTIAL
    return p


GROUPS = {
    "indices": lambda: [(s, {"name": n, "region": r, "country": c, "note": note}) for s, n, r, c, note in ins.INDICES],
    "fx": lambda: [(s, {"name": n}) for s, n in ins.FX],
    "commodities": lambda: [(s, {"name": n, "group": g, "venue": ex, "unit": u, "contract": ct, "kind": "future"})
                            for s, n, g, ex, u, ct in ins.COMMODITIES],
    "us_yields": lambda: [(s, {"name": n, "unit": u}) for s, n, u in ins.US_YIELDS],
    "crypto": lambda: [(s, {"name": n}) for s, n in ins.CRYPTO_OVERVIEW],
    "sectors_us": lambda: [(s, {"name": n}) for s, n in ins.SECTORS_US],
}


async def monitor(group: str) -> dict:
    if group not in GROUPS:
        raise KeyError(group)
    rows, errors, qmeta = await build_rows(GROUPS[group]())
    note = None
    if group == "commodities":
        note = ("Front-month FUTURES prices (continuous contract, rolls at expiry) - not spot. "
                "Units per row. Delayed per exchange rules.")
    if group == "us_yields":
        note = "CBOE yield indices on US Treasuries, in percent."
    return envelope(rows, _prov(rows, qmeta, note), errors)


async def heatmap(universe: str) -> dict:
    if universe == "world":
        items = [(s, {"name": n, "region": r, "country": c}) for s, n, r, c, _ in ins.INDICES if s != "^VIX"]
        rows, errors, qmeta = await build_rows(items)
        return envelope(rows, _prov(rows, qmeta), errors)
    if universe == "sectors_us":
        return await monitor("sectors_us")
    syms = ins.MEGA_CAPS_US if universe == "us_megacaps" else ins.CAC40 if universe == "cac40" else None
    if syms is None:
        raise KeyError(universe)
    qmap, qmeta = await get_quotes(syms)
    rows = [
        {"symbol": s, "name": (qmap.get(s) or {}).get("short_name") or s,
         "price": (qmap.get(s) or {}).get("price"), "change_pct": (qmap.get(s) or {}).get("change_pct"),
         "market_cap": (qmap.get(s) or {}).get("market_cap"), "currency": (qmap.get(s) or {}).get("currency"),
         "market_time": (qmap.get(s) or {}).get("market_time"),
         "delay_minutes": (qmap.get(s) or {}).get("delay_minutes"),
         "price_source": (qmap.get(s) or {}).get("price_source")}
        for s in syms
    ]
    return envelope(rows, _prov(rows, qmeta, "Tile size = market capitalisation; colour = daily % change."))


async def history(symbol: str, range_: str, interval: str) -> dict:
    h, meta = await get_history(symbol, range_, interval)
    closes = [b["c"] for b in h["bars"]]
    p = Provenance(**YAHOO, timeliness=Timeliness.DELAYED if interval[-1] in "mh" else Timeliness.EOD,
                   frequency=interval, currency=h.get("currency"),
                   as_of=ts_to_dt(h.get("market_time")),
                   note="Daily bars are unadjusted closes; 'a' = dividend/split adjusted close.")
    apply_meta(p, meta)
    stats = {
        "vol_1y": perf.annualized_vol(closes[-253:]),
        "max_drawdown": perf.max_drawdown(closes)["max_drawdown"] if closes else None,
        "rsi14": perf.rsi(closes) if len(closes) > 15 else None,
        "sma50": perf.sma(closes, 50)[-1] if len(closes) >= 50 else None,
        "sma200": perf.sma(closes, 200)[-1] if len(closes) >= 200 else None,
    }
    return envelope({**h, "stats": stats}, p)


def _round4(values: list[float | None]) -> list[float | None]:
    return [None if v is None else round(v, 4) for v in values]


async def compare(symbols: list[str], range_: str = "1y", window: int | None = None) -> dict:
    hs = await asyncio.gather(*(get_history(s, range_, "1d") for s in symbols), return_exceptions=True)
    series: dict[str, list[dict]] = {}
    errors = []
    names, offsets, kinds = {}, {}, set()
    for s, h in zip(symbols, hs):
        if isinstance(h, BaseException):
            errors.append(f"{s}: {h}")
            continue
        series[s] = h[0]["bars"]
        names[s] = h[0].get("name")
        offsets[s] = h[0].get("utc_offset") or 0
        kinds.add(h[0].get("instrument_type"))
    if not series:
        return envelope({"dates": [], "series": {}, "stats": {}, "correlation": {}},
                        Provenance(**YAHOO, status=Status.ERROR), errors)
    dates, aligned = perf.align_series(series, offsets)
    periods = 365 if kinds == {"CRYPTOCURRENCY"} else 252
    stats = {}
    for s, closes in aligned.items():
        stats[s] = {
            "name": names.get(s),
            "total_return": perf.pct(closes[-1], closes[0]) if closes else None,
            "vol": perf.annualized_vol(closes, periods),
            "max_drawdown": perf.max_drawdown(closes)["max_drawdown"] if closes else None,
            "sharpe_rf0": perf.sharpe(closes, periods=periods),
        }
    out = {
        "dates": dates,
        "series": {s: [round(x, 4) for x in perf.normalize(c)] for s, c in aligned.items()},
        "stats": stats,
        "correlation": perf.correlation_matrix(aligned),
        "note": "Series aligned on common trading days (date of each exchange), rebased to 100, local currencies, "
                "price return.",
    }
    if window:
        first = symbols[0] if symbols[0] in aligned else None  # never another reference than the first of the list
        out["rolling"] = {
            "window": window, "periods": periods, "returns": max(len(dates) - 1, 0), "reference": first,
            "vol": {s: _round4(perf.rolling_vol(c, window, periods)) for s, c in aligned.items()},
            "corr": {s: _round4(perf.rolling_corr(aligned[first], c, window)) for s, c in aligned.items()
                     if s != first} if first else {},
        }
    return envelope(out, Provenance(**YAHOO, timeliness=Timeliness.EOD, frequency="D",
                                    status=Status.PARTIAL if errors else Status.OK), errors)


async def search(q: str) -> dict:
    res, meta = await cached(f"ys:{q.lower()}", 3600, lambda: yahoo.search(q, 12, 0))
    p = Provenance(**YAHOO, timeliness=Timeliness.REFERENCE)
    return envelope(res["quotes"], apply_meta(p, meta))


async def quotes_env(symbols: list[str]) -> dict:
    qmap, meta = await get_quotes(symbols)
    rows: list[Any] = [qmap.get(s) or qmap.get(s.upper()) or {"symbol": s, "price": None} for s in symbols]
    return envelope(rows, _prov(rows, meta))


async def fx_matrix() -> dict:
    """Cross rates between major currencies, derived from USD pairs (triangulation)."""
    pairs = {c: f"USD{c}=X" for c in ins.FX_MAJORS if c != "USD"}
    qmap, meta = await get_quotes(list(pairs.values()))
    per_usd: dict[str, float] = {"USD": 1.0}  # units of currency per 1 USD
    chg: dict[str, float] = {"USD": 0.0}
    for c, s in pairs.items():
        q = qmap.get(s) or {}
        if q.get("price"):
            per_usd[c] = q["price"]
            chg[c] = q.get("change_pct") or 0.0
    ccys = [c for c in ins.FX_MAJORS if c in per_usd]
    matrix = {a: {b: per_usd[b] / per_usd[a] for b in ccys} for a in ccys}
    # % change of 1 unit of A in B ~ (1+chg_B)/(1+chg_A) - 1
    chg_m = {a: {b: ((1 + chg[b] / 100) / (1 + chg[a] / 100) - 1) * 100 for b in ccys} for a in ccys}
    p = Provenance(**YAHOO, timeliness=Timeliness.DELAYED,
                   note="Cross rates triangulated from USD pairs: row currency 1 unit = value in column currency.")
    apply_meta(p, meta)
    return envelope({"currencies": ccys, "matrix": matrix, "change_pct": chg_m}, p)


async def commodity_spot() -> dict:
    from app.providers import stats

    async def one(sid):
        res, _ = await cached(f"fred:{sid}:spot", 6 * 3600, lambda: stats.fred_series(sid, start="2015-01-01"))
        return res["points"]

    res = await asyncio.gather(*(one(s) for s, *_ in ins.COMMODITY_SPOT_FRED), return_exceptions=True)
    rows, errors = [], []
    for (sid, name, unit, src), pts in zip(ins.COMMODITY_SPOT_FRED, res):
        if isinstance(pts, BaseException) or not pts:
            errors.append(f"{sid}: {pts}")
            continue
        rows.append({"series_id": sid, "name": name, "unit": unit, "source": src, "date": pts[-1]["date"],
                     "value": pts[-1]["value"], "history": pts[-520:], "kind": "spot"})
    p = Provenance(source="FRED (U.S. Energy Information Administration)", source_id="fred", timeliness=Timeliness.EOD,
                   frequency="D", note="Physical SPOT prices published by the EIA with a lag of a few days - "
                                       "distinct from the front-month futures shown above.",
                   status=Status.PARTIAL if errors else Status.OK)
    return envelope(rows, p, errors)
