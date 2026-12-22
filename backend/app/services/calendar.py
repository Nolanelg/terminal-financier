"""Financial calendar: economic releases (with consensus where the vendor publishes one), earnings,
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


def _range_query(start: date, end: date, extra: list[dict] | None = None) -> dict:
    ops = [{"operator": "gte", "operands": ["startdatetime", start.isoformat()]},
           {"operator": "lte", "operands": ["startdatetime", end.isoformat()]}]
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


async def earnings(start: date, end: date, region: str = "us") -> list[dict]:
    extra = [{"operator": "eq", "operands": ["region", region]}] if region else []
    rows = await yahoo.visualization("earnings", EARN_FIELDS, _range_query(start, end, extra), "intradaymarketcap",
                                     "DESC", 250)
    return [{
        "type": "earnings", "time": r.get("startdatetime"), "symbol": r.get("ticker"),
        "title": r.get("companyshortname"), "event": r.get("eventname"),
        "timing": {"BMO": "Before open", "AMC": "After close", "TAS": "Time not supplied", "TNS": "Time not supplied"}
        .get(r.get("startdatetimetype"), r.get("startdatetimetype")),
        "eps_estimate": r.get("epsestimate"), "eps_actual": r.get("epsactual"),
        "surprise_pct": r.get("epssurprisepct"), "market_cap": r.get("intradaymarketcap"),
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
            ev, _ = await cached(f"cal:earn:{start}:{end}:{region}", 3600, lambda: earnings(start, end, region))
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
            events += [e for e in own if start.isoformat() <= e["time"][:10] <= end.isoformat()]
        except Exception as exc:
            errors.append(f"own instruments: {exc}")
    events.sort(key=lambda e: e.get("time") or "")
    p = Provenance(source="Yahoo Finance calendars; Fed & ECB websites", source_id="yahoo",
                   timeliness=Timeliness.DELAYED,
                   note="Times in UTC (converted to your timezone in the UI). Consensus = figure published by "
                        "Yahoo's calendar vendor; blank when none is published - never estimated by the terminal.",
                   status=Status.PARTIAL if errors else Status.OK)
    return envelope({"start": start.isoformat(), "end": end.isoformat(), "events": events}, p, errors)


def default_range() -> tuple[date, date]:
    today = date.today()
    return today - timedelta(days=today.weekday()), today - timedelta(days=today.weekday()) + timedelta(days=13)
