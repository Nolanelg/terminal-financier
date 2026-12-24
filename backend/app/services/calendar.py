"""Financial calendar: economic releases (Yahoo gives no consensus for them, checked in December 2026), earnings,
central-bank meetings, and ex-dividend / earnings dates of the user's own instruments."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

from app.core.db import get_db
from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import yahoo
from app.providers.yahoo import _num
from app.services.base import cached

ECON_FIELDS = ["econ_release", "country_code", "startdatetime", "period", "after_release_actual",
               "consensus_estimate", "prior_release_actual", "originally_reported_actual"]
EARN_FIELDS = ["ticker", "companyshortname", "eventname", "startdatetime", "startdatetimetype", "epsestimate",
               "epsactual", "epssurprisepct", "intradaymarketcap"]
MIDNIGHT = "T00:00:00.000Z"
MIN_ESTIMATE = 0.10  # expected earnings per share below which a surprise in % means nothing


def _range_query(start: date, end: date, extra: list[dict] | None = None) -> dict:
    # whole days in UTC, the last one included (for Yahoo a date alone is midnight in New York)
    ops = [{"operator": "gte", "operands": ["startdatetime", f"{start}{MIDNIGHT}"]},
           {"operator": "lt", "operands": ["startdatetime", f"{end + timedelta(days=1)}{MIDNIGHT}"]}]
    return {"operator": "and", "operands": ops + (extra or [])}


def _clean_num(x):
    if x in (None, "", "-"):
        return None
    return x


async def economic(start: date, end: date) -> list[dict]:
    rows = []
    offset = 0
    while True:
        batch = await yahoo.visualization("economic_event", ECON_FIELDS, _range_query(start, end), "startdatetime",
                                          "ASC", 250, offset)
        rows += batch
        if len(batch) < 250 or offset > 1500:
            break
        offset += 250
    return [{
        "type": "economic", "time": r.get("startdatetime"), "country": r.get("country_code"),
        "title": (r.get("econ_release") or "").rstrip(" *"),
        "period": r.get("period"), "actual": _clean_num(r.get("after_release_actual")),
        "consensus": _clean_num(r.get("consensus_estimate")), "prior": _clean_num(r.get("prior_release_actual")),
        "revised_from": _clean_num(r.get("originally_reported_actual")),
    } for r in rows]


def shown_surprise(estimate: float | None, actual: float | None, pct: float | None) -> float | None:
    """Yahoo's surprise in %, or None when it would mislead: a figure is missing, the expected earnings are negative
    or close to zero, or the percentage does not follow from the two figures as displayed (2 decimals)."""
    if estimate is None or actual is None or pct is None or estimate < MIN_ESTIMATE:
        return None
    e, a, shown = round(estimate, 2), round(actual, 2), round(pct, 1)
    if (shown > 0 and a <= e) or (shown < 0 and a >= e):
        return None
    ratios = [(a + da) / (e + de) for da in (-0.005, 0.005) for de in (-0.005, 0.005)]
    return pct if min(ratios) - 0.001 <= 1 + pct / 100 <= max(ratios) + 0.001 else None


def _one_line(rows: list[dict], company) -> list[dict]:
    """One line per company and day: Germany's main exchange (Xetra, .DE) if it is there, else the first."""
    kept: dict[tuple, dict] = {}
    for r in rows:
        key = (r["startdatetime"][:10], company(r))
        if key not in kept or r["ticker"].endswith(".DE"):
            kept[key] = r
    return list(kept.values())


async def earnings(start: date, end: date, region: str = "us") -> list[dict]:
    extra = [{"operator": "eq", "operands": ["region", region]}] if region else []
    # "earnings" is another, nearly empty calendar (conference calls); the results are in "sp_earnings"
    rows = await yahoo.visualization("sp_earnings", EARN_FIELDS, _range_query(start, end, extra), "intradaymarketcap",
                                     "DESC", 250)
    # Germany: the same result comes once per stock exchange (LIN.DE, LIN.F...). One line is enough.
    rows = _one_line(rows, lambda r: r["ticker"].split(".")[0])
    rows = _one_line(rows, lambda r: (r.get("companyshortname") or r["ticker"], r.get("epsestimate"),
                                      r.get("epsactual")))

    def no_time(r: dict) -> bool:  # TAS = exact time, except midnight: only the day is known
        return r.get("startdatetimetype") == "TNS" or (r.get("startdatetime") or "").endswith(MIDNIGHT)

    return [{
        "type": "earnings", "time": r.get("startdatetime"), "all_day": no_time(r), "symbol": r.get("ticker"),
        "title": r.get("companyshortname") or r.get("ticker"), "event": r.get("eventname"),
        "timing": "Time not supplied" if no_time(r) else {"BMO": "Before open", "AMC": "After close"}
        .get(r.get("startdatetimetype")),
        "eps_estimate": r.get("epsestimate"), "eps_actual": r.get("epsactual"),
        "surprise_pct": shown_surprise(r.get("epsestimate"), r.get("epsactual"), r.get("epssurprisepct")),
        "market_cap": r.get("intradaymarketcap"),
    } for r in rows]


def tracked_symbols() -> list[str]:
    db = get_db()
    syms = set(db.kv_get("settings", "watchlist", []) or [])
    for r in db.query("SELECT DISTINCT symbol FROM transactions WHERE type IN ('BUY','SELL')"):
        syms.add(r["symbol"])
    return sorted(s for s in syms if s and not s.startswith("^") and "=" not in s and "-USD" not in s)[:40]


async def own_instruments() -> list[dict]:
    syms = tracked_symbols()

    async def one(s):
        try:
            d, _ = await cached(f"ycal:{s}", 12 * 3600, lambda: yahoo.quote_summary(s, ["calendarEvents", "price"]))
        except Exception:
            return []
        ce = d.get("calendarEvents") or {}
        name = (d.get("price") or {}).get("shortName") or s
        out = []
        for x in (ce.get("earnings") or {}).get("earningsDate") or []:
            t = _num(x)
            if t:
                out.append({"type": "earnings", "time": datetime.fromtimestamp(t, tz=timezone.utc).isoformat(),
                            "symbol": s, "title": name, "event": "Earnings (date may be estimated)",
                            "eps_estimate": _num((ce.get("earnings") or {}).get("earningsAverage")), "own": True})
        for k, label in (("exDividendDate", "Ex-dividend date"), ("dividendDate", "Dividend payment date")):
            t = _num(ce.get(k))
            if t:
                out.append({"type": "dividend", "time": datetime.fromtimestamp(t, tz=timezone.utc).isoformat(),
                            "symbol": s, "title": f"{name} - {label}", "own": True})
        return out

    res = await asyncio.gather(*(one(s) for s in syms))
    return [e for r in res for e in r]


def merge_own(events: list[dict], own: list[dict]) -> list[dict]:
    """Adds the dates of the user's instruments. A company already in the results calendar keeps that line only (it has
    the figures), marked as the user's: its own date, sometimes estimated, can be a few days off."""
    def day(e: dict) -> date:
        return date.fromisoformat(e["time"][:10])

    ern = {e["symbol"]: day(e) for e in events if e["type"] == "earnings"}
    twice = [e for e in own if e["type"] == "earnings" and e["symbol"] in ern
             and abs(day(e) - ern[e["symbol"]]) <= timedelta(days=7)]
    mine = {e["symbol"] for e in twice}
    return ([{**e, "own": True} if e["type"] == "earnings" and e["symbol"] in mine else e for e in events]
            + [e for e in own if e not in twice])


async def calendar(start: date, end: date, kinds: set[str], region: str = "us") -> dict:
    errors = []
    events: list[dict] = []
    if "economic" in kinds:
        try:
            ev, _ = await cached(f"cal:econ:{start}:{end}", 1800, lambda: economic(start, end))
            events += ev
        except Exception as exc:
            errors.append(f"economic: {exc}")
    if "earnings" in kinds:
        try:
            ev, _ = await cached(f"cal:results:{start}:{end}:{region}", 3600, lambda: earnings(start, end, region))
            events += ev
        except Exception as exc:
            errors.append(f"earnings: {exc}")
    if "central_banks" in kinds:
        from app.services.centralbanks import meetings

        mtg, errs = await meetings()
        errors += errs
        events += [{"type": "central_bank", "time": f"{m['end']}T00:00:00Z", "title": m["title"],
                    "country": {"FED": "US", "ECB": "EA"}[m["bank"]], "bank": m["bank"], "url": m["url"],
                    "all_day": True}
                   for m in mtg if start.isoformat() <= m["end"] <= end.isoformat()]
    if "own" in kinds:
        try:
            own = await own_instruments()
            events = merge_own(events, [e for e in own if start.isoformat() <= e["time"][:10] <= end.isoformat()])
        except Exception as exc:
            errors.append(f"own instruments: {exc}")
    events.sort(key=lambda e: (e.get("time") or "")[:10 if e.get("all_day") else None])  # no time: first of the day
    p = Provenance(source="Yahoo Finance calendars; Fed & ECB websites", source_id="yahoo",
                   timeliness=Timeliness.DELAYED,
                   note="Times in UTC (converted to your timezone in the UI). Yahoo currently gives no consensus for "
                        "economic releases: it stays blank, never estimated by the terminal. For company results, "
                        "consensus = expected earnings per share published by Yahoo.",
                   status=Status.PARTIAL if errors else Status.OK)
    return envelope({"start": start.isoformat(), "end": end.isoformat(), "events": events}, p, errors)


def default_range() -> tuple[date, date]:
    today = date.today()
    return today - timedelta(days=today.weekday()), today - timedelta(days=today.weekday()) + timedelta(days=13)
