"""Rule-based analysis layer (local, free, deterministic - no paid AI dependency).

Every generated statement carries a ``kind``:
  * "fact"           - a value read from a source (e.g. "S&P 500 closed at 6,800")
  * "calculation"    - derived by the terminal with a documented formula (z-score, SMA, RSI...)
  * "interpretation" - a rule-based reading of calculations (e.g. "above its 200-day average:
                        long-term uptrend by the usual technical convention"). Never advice.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

from app.analytics import briefing as rules
from app.analytics import perf
from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.services import instruments as ins
from app.services import market

DISCLAIMER = ("Automated, rule-based summary of public data. Facts, calculations and interpretations are labelled. "
              "Not investment advice; no forecast is implied.")
KEY_FIGURES = ("^GSPC", "^STOXX50E", "^TNX", "EURUSD=X", "GC=F", "CL=F", "BTC-USD", "^VIX")
PRICE_GROUPS = ("indices", "us_yields", "fx", "commodities", "crypto")
YIELDS = {s for s, *_ in ins.US_YIELDS}


def technical_profile(bars: list[dict], change_pct: float | None) -> dict:
    closes = [b["c"] for b in bars]
    if len(closes) < 30:
        return {}
    last = closes[-1]
    s50 = perf.sma(closes, 50)[-1] if len(closes) >= 50 else None
    s200 = perf.sma(closes, 200)[-1] if len(closes) >= 200 else None
    hi = max(closes[-252:])
    lo = min(closes[-252:])
    return {
        "zscore": perf.zscore_of_move(closes, change_pct),
        "rsi14": perf.rsi(closes[-200:]),
        "sma50": s50, "sma200": s200,
        "above_sma50": last > s50 if s50 else None,
        "above_sma200": last > s200 if s200 else None,
        "golden_cross": (s50 > s200) if s50 and s200 else None,
        "pct_from_52w_high": perf.pct(last, hi),
        "pct_from_52w_low": perf.pct(last, lo),
        "range_position": (last - lo) / (hi - lo) * 100 if hi > lo else None,
        "vol_1y": perf.annualized_vol(closes[-253:]),
    }


def statements_for(name: str, row: dict, tech: dict) -> list[dict]:
    out = []
    if row.get("change_pct") is not None:
        if row.get("change_bp") is not None:  # yields
            day, ytd = f"{row['change_bp']:+.1f} bp", (row.get("perf_bp") or {}).get("YTD")
            ytd = f"{ytd:+.0f} bp" if ytd is not None else None
        else:
            day, ytd = f"{row['change_pct']:+.2f}%", (row.get("perf") or {}).get("YTD")
            ytd = f"{ytd:+.1f}%" if ytd is not None else None
        out.append({"kind": "fact", "text": f"{name}: {day} in the latest session" + (f", {ytd} YTD." if ytd else ".")})
    z = tech.get("zscore")
    if z is not None and abs(z) >= 2:
        out.append({"kind": "calculation", "text": f"{name}: last daily move is {z:+.1f} standard deviations vs its "
                                                   f"1-year distribution (unusual move)."})
    if row.get("symbol") == "^VIX":
        return out  # volatility reverts to its mean: trend and overbought conventions do not apply to it
    if tech.get("above_sma200") is not None:
        out.append({"kind": "interpretation", "text": f"{name} trades {'above' if tech['above_sma200'] else 'below'} "
                    f"its 200-day moving average ({'long-term uptrend' if tech['above_sma200'] else 'long-term downtrend'}"
                    " by the usual technical convention)."})
    r = tech.get("rsi14")
    if r is not None and (r >= 70 or r <= 30):
        out.append({"kind": "interpretation", "text": f"{name}: RSI(14) at {r:.0f} - conventionally "
                                                      f"{'overbought' if r >= 70 else 'oversold'} territory."})
    if tech.get("pct_from_52w_high") is not None and tech["pct_from_52w_high"] > -1:
        out.append({"kind": "fact", "text": f"{name} is within 1% of its 52-week high."})
    return out


async def _row_with_tech(rows: list[dict]) -> list[dict]:
    async def one(r):
        try:
            h, _ = await market.get_history(r["symbol"], "2y", "1d")
            return {**r, "tech": technical_profile(h["bars"], r.get("change_pct"))}
        except Exception:
            return {**r, "tech": {}}

    return await asyncio.gather(*(one(r) for r in rows))


async def briefing() -> dict:
    groups = await asyncio.gather(*(market.monitor(g) for g in PRICE_GROUPS), return_exceptions=True)
    data: dict = {"generated_at": datetime.now(timezone.utc).isoformat(), "sections": {}, "unusual": [],
                  "statements": [], "disclaimer": DISCLAIMER}
    errors = []
    all_rows = []
    for n, g in zip(PRICE_GROUPS, groups):
        if isinstance(g, BaseException):
            errors.append(f"{n}: {g}")
            continue
        rows = [r for r in g["data"] if r.get("price") is not None]
        data["sections"][n] = rows
        all_rows += [{**r, "group": n} for r in rows]
    now = datetime.now(timezone.utc)
    enriched = await _row_with_tech(all_rows)
    for r in enriched:
        z = r["tech"].get("zscore")
        if z is not None and abs(z) >= 2:
            data["unusual"].append({"symbol": r["symbol"], "name": r["name"], "group": r["group"],
                                    "change_pct": r["change_pct"], "change_bp": r.get("change_bp"), "zscore": z})
    data["unusual"].sort(key=lambda x: -abs(x["zscore"]))
    by_symbol = {r["symbol"]: r for r in enriched}
    idx = [r for r in enriched if r["group"] == "indices" and r["symbol"] != "^VIX" and r["change_pct"] is not None]
    up = sum(1 for r in idx if r["change_pct"] > 0)
    data["headline"] = rules.headline(up, len(idx), (by_symbol.get("^VIX") or {}).get("price"))
    data["regions"] = rules.breadth_by_region([r for r in idx if r["region"] != "Global"], now)
    data["key"] = [
        {k: r.get(k) for k in ("symbol", "name", "price", "change_pct", "change_bp", "spark", "market_time")}
        | {"live": rules.is_live(r.get("market_time"), now),
           "above_sma200": None if s == "^VIX" else r["tech"].get("above_sma200")}
        for s in KEY_FIGURES if (r := by_symbol.get(s))
    ]
    if idx:
        data["statements"].append({"kind": "calculation", "text": f"{up} of {len(idx)} tracked equity indices are up "
                                                                  "in their latest session."})
        best, worst = max(idx, key=lambda r: r["change_pct"]), min(idx, key=lambda r: r["change_pct"])
        data["statements"].append({"kind": "fact", "text": f"Best: {best['name']} {best['change_pct']:+.2f}%. "
                                                           f"Worst: {worst['name']} {worst['change_pct']:+.2f}%."})
        above = sum(1 for r in idx if r["tech"].get("above_sma200"))
        data["statements"].append({"kind": "calculation", "text": f"{above} of {len(idx)} indices trade above their "
                                                                  f"200-day moving average."})
    for s in KEY_FIGURES:
        if r := by_symbol.get(s):
            data["statements"] += statements_for(r["name"], r, r["tech"])
    p = Provenance(source="Computed by the terminal from Yahoo Finance data", source_id="yahoo",
                   timeliness=Timeliness.DELAYED, note=DISCLAIMER,
                   status=Status.PARTIAL if errors else Status.OK)
    return envelope(data, p, errors)


async def agenda(own: bool = True) -> dict:
    """What is next and what to read. Apart from ``briefing`` so that a slow feed never delays the prices.
    ``own=False`` leaves out the dates of the user's instruments (portfolio, watchlist)."""
    from app.services import calendar, news

    now, today = datetime.now(timezone.utc), date.today()
    cal, feed = await asyncio.gather(
        calendar.calendar(today, today + timedelta(days=7),
                          {"economic", "earnings", "central_banks"} | ({"own"} if own else set())),
        news.feed(hours=48), return_exceptions=True)
    data: dict = {"events": [], "news": []}
    errors = []
    if isinstance(cal, BaseException):
        errors.append(f"calendar: {cal}")
    else:
        data["events"], errors = rules.pick_events(cal["data"]["events"], now), errors + cal["errors"]
    if isinstance(feed, BaseException):
        errors.append(f"news: {feed}")
    else:
        data["news"], errors = rules.pick_news(feed["data"]["items"], now), errors + feed["errors"]
    p = Provenance(source="Yahoo Finance calendars, Fed & ECB websites, RSS feeds", source_id="yahoo",
                   timeliness=Timeliness.DELAYED, status=Status.PARTIAL if errors else Status.OK,
                   note="Selected by fixed rules (kind of release, country, asset classes concerned, age).")
    return envelope(data, p, errors)


async def security(symbol: str) -> dict:
    h, _ = await market.get_history(symbol, "2y", "1d")
    change = perf.pct(h["bars"][-1]["c"], h["bars"][-2]["c"]) if len(h["bars"]) > 1 else None
    tech = technical_profile(h["bars"], change)
    row = {"symbol": symbol, "change_pct": change, "perf": perf.period_returns(h["bars"], h.get("price"))}
    if symbol in YIELDS and change is not None:
        row["change_bp"] = (h["bars"][-1]["c"] - h["bars"][-2]["c"]) * 100
        row["perf_bp"] = {k: perf.yield_change_bp(h["bars"][-1]["c"], v) for k, v in row["perf"].items()}
    st = statements_for(h.get("name") or symbol, row, tech)
    try:
        from app.services.equity import _fundamentals, compute_ratios

        fund, _ = await _fundamentals(symbol, "annual")
        ratios = compute_ratios(fund)
        ps = sorted(ratios)
        src = fund["line_sources"].get("TotalRevenue")
        if len(ps) >= 2:
            a, b = ratios[ps[-2]], ratios[ps[-1]]
            if a.get("operating_margin") is not None and b.get("operating_margin") is not None:
                d = b["operating_margin"] - a["operating_margin"]
                st.append({"kind": "calculation", "text": f"Operating margin {b['operating_margin']:.1f}% in FY "
                                                          f"{ps[-1][:4]} ({d:+.1f} pts vs prior year)."
                                                          + (f" (revenue: {src})" if src else "")})
            if b.get("revenue_growth") is not None:
                st.append({"kind": "calculation", "text": f"Revenue growth FY{ps[-1][:4]}: {b['revenue_growth']:+.1f}%."
                                                          + (f" (revenue: {src})" if src else "")})
            if b.get("net_debt_to_ebitda") is not None:
                st.append({"kind": "calculation", "text": f"Net debt / EBITDA: {b['net_debt_to_ebitda']:.2f}x."})
    except Exception:
        pass
    p = Provenance(source="Computed by the terminal from Yahoo Finance data", source_id="yahoo",
                   timeliness=Timeliness.EOD, note=DISCLAIMER)
    return envelope({"symbol": symbol, "technical": tech, "statements": st, "disclaimer": DISCLAIMER}, p)
