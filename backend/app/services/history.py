"""Daily history: one snapshot a day of what the terminal showed, to check later whether a signal was right.

- One per day in the PC's local time, taken in the background when the terminal starts, then after midnight if it stays
  open. A finished snapshot is final: the database itself refuses any change (see ``HISTORY_SCHEMA``).
- No current quotes from Yahoo, no snapshot: nothing is saved and a new try is made every 15 minutes. If only a
  secondary part is missing, the rest is saved and ``missing`` says what is not there.
- A day without a snapshot stays empty: past values are never made up afterwards.
- Never in a snapshot: mini-charts, portfolio, watchlist.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any, Awaitable, Callable

from app.analytics import perf
from app.core.context import get_cache
from app.core.db import get_db
from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.services import insights, macro, market
from app.services.base import apply_meta

log = logging.getLogger(__name__)

RETRY_EVERY = timedelta(minutes=15)
CHECK_EVERY = 60  # seconds: short, so that midnight and a PC that wakes up are noticed
PART_TIMEOUT = 120  # seconds left to a secondary part before the snapshot is saved without it
MACRO_COUNTRIES = ("US", "EA", "FR")
PRICE_FIELDS = ("symbol", "name", "price", "change", "change_pct", "change_bp", "perf", "perf_bp", "unit", "currency",
                "market_time", "price_source")
EVENT_FIELDS = ("type", "time", "all_day", "country", "symbol", "title", "period", "timing", "eps_estimate", "prior",
                "url")
NEWS_FIELDS = ("title", "url", "source", "published")


def _tidy(x: Any) -> Any:
    """Same content, smaller: 6 decimals at most (Yahoo sends 6912.02001953125)."""
    if isinstance(x, dict):
        return {k: _tidy(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_tidy(v) for v in x]
    if isinstance(x, float):
        return round(x, 6) if math.isfinite(x) else None
    return x


def _pick(row: dict, fields: tuple[str, ...]) -> dict:
    return {k: row[k] for k in fields if row.get(k) is not None}


# ----------------------------------------------------------------------------- collecting
async def _part(label: str, coro: Awaitable[dict]) -> tuple[dict | None, list[str]]:
    """A secondary part, or the reason why it is not there."""
    try:
        return await asyncio.wait_for(coro, PART_TIMEOUT), []
    except TimeoutError:
        return None, [f"{label}: no answer in time"]
    except Exception as exc:
        return None, [f"{label}: {str(exc)[:200] or type(exc).__name__}"]


async def _macro(country: str) -> dict:
    cache = get_cache()
    before = cache.refreshed
    env = await macro.dashboard(country)
    await cache.settle()
    if cache.refreshed != before:  # the first answer held the copies of the last opening: read the new ones
        env = await macro.dashboard(country)
    return env


def _macro_rows(rows: list[dict]) -> list[dict]:
    return [{**{k: r[k] for k in ("id", "name", "category", "source", "unit", "frequency", "polarity")},
             "date": r["latest"]["date"], "value": r["latest"]["value"],
             "previous": (r["previous"] or {}).get("value"), "change": r["change"], "stale": r["status"] == "stale"}
            for r in rows if r["latest"]]


async def take(clock: Callable[[], datetime]) -> tuple[str, str, dict]:
    """(day, exact time, content). UpstreamError if Yahoo does not give the current quotes."""
    await market.require_quotes(insights.PRICE_GROUPS)
    at = clock()  # the time and the day of the prices, even if they were asked for just before midnight
    brief = (await insights.briefing())["data"]
    prices = [{"group": g, **_pick(r, PRICE_FIELDS)} for g, rows in brief["sections"].items() for r in rows]
    missing = []
    have = {p["symbol"] for p in prices}
    if gone := [x["name"] for g in insights.PRICE_GROUPS for s, x in market.GROUPS[g]() if s not in have]:
        missing.append(f"Prices: {', '.join(gone)}")
    if blind := [r["name"] for rows in brief["sections"].values() for r in rows if r["vol_1y"] is None]:
        missing.append(f"Unusual moves: not enough price history for {', '.join(blind)}")

    (agenda, notes), *countries = await asyncio.gather(
        _part("Events and headlines", insights.agenda(own=False)),  # own=False: nothing about the portfolio
        *(_part(f"Macro {c}", _macro(c)) for c in MACRO_COUNTRIES))
    missing += notes + [f"Events and headlines: {e}" for e in (agenda or {}).get("errors", [])]
    figures = {}
    for c, (env, notes) in zip(MACRO_COUNTRIES, countries):
        rows = env["data"] if env else []
        figures[c] = _macro_rows(rows)
        lost = [r["name"] for r in rows if not r["latest"]]
        missing += notes or ([f"Macro {c}: no figure" + (f" for {', '.join(lost)}" if figures[c] else "")] if lost else [])

    chosen = (agenda or {}).get("data") or {"events": [], "news": []}
    return at.date().isoformat(), at.isoformat(timespec="seconds"), _tidy({
        "headline": brief["headline"], "statements": brief["statements"], "unusual": brief["unusual"],
        "key": [k["symbol"] for k in brief["key"]], "prices": prices, "macro": figures,
        "events": [_pick(e, EVENT_FIELDS) for e in chosen["events"]],
        "news": [_pick(n, NEWS_FIELDS) for n in chosen["news"]], "missing": missing})


# ----------------------------------------------------------------------------- storage
def save(day: str, taken_at: str, content: dict) -> None:
    try:
        get_db().execute("INSERT INTO daily_snapshots(day,taken_at,missing,data) VALUES(?,?,?,?)",
                         (day, taken_at, len(content["missing"]),
                          json.dumps(content, ensure_ascii=False, separators=(",", ":"))))
    except sqlite3.IntegrityError:
        log.warning("daily snapshot of %s already taken: kept as it is", day)


def load(day: str) -> dict | None:
    row = get_db().one("SELECT * FROM daily_snapshots WHERE day=?", (day,))
    return {"day": row["day"], "taken_at": row["taken_at"], **json.loads(row["data"])} if row else None


# ----------------------------------------------------------------------------- schedule
class Recorder:
    """Takes the snapshot of the day as soon as possible. ``clock``: local time of the PC."""

    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now().astimezone()):
        self.clock = clock
        self.last_try: datetime | None = None
        self.problem: str | None = None

    async def tick(self) -> None:
        now = self.clock()
        if get_db().one("SELECT 1 FROM daily_snapshots WHERE day=?", (now.date().isoformat(),)):
            return
        if self.last_try and timedelta(0) <= now - self.last_try < RETRY_EVERY:
            return
        self.last_try = now
        try:
            save(*await take(self.clock))
        except Exception as exc:
            self.problem = str(exc) or type(exc).__name__
            log.warning("no daily snapshot, new try in 15 minutes: %s", self.problem)
        else:
            self.last_try = self.problem = None

    def overview(self) -> dict:
        """Every day from the first snapshot to today, the latest first; the missed ones are part of the list."""
        rows = {r["day"]: r for r in get_db().query("SELECT day, taken_at, missing FROM daily_snapshots")}
        today = self.clock().date()
        first, last = (date.fromisoformat(f([*rows, today.isoformat()])) for f in (min, max))
        days = [(last - timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
        return {"days": [{"state": "saved", **rows[d]} if d in rows else
                         {"day": d, "state": "waiting" if d == today.isoformat() else "missed"} for d in days],
                "problem": self.problem,
                "next_try": (self.last_try + RETRY_EVERY).isoformat() if self.problem and self.last_try else None}


recorder = Recorder()


async def loop() -> None:
    await asyncio.sleep(5)  # lets the page that opens with the terminal go first: the copies are shared
    while True:
        try:
            await recorder.tick()
        except Exception as exc:  # the loop must never die
            log.exception("daily history: %s", exc)
        await asyncio.sleep(CHECK_EVERY)


# ----------------------------------------------------------------------------- then and now
async def since(day: str) -> dict:
    """Current price of the key figures and unusual moves of a snapshot, and the gap: % or, for yields, basis points."""
    snap = load(day)
    if not snap:
        raise KeyError(day)
    shown = {*snap["key"], *(u["symbol"] for u in snap["unusual"])}
    then = [p for p in snap["prices"] if p["symbol"] in shown]
    # whole groups, as the market panels ask for them: the same copy serves both
    groups = [g for g in market.GROUPS if any(p["group"] == g for p in then)]
    res = await asyncio.gather(*(market.get_quotes([s for s, _ in market.GROUPS[g]()]) for g in groups),
                               return_exceptions=True)
    failed = [r for r in res if isinstance(r, BaseException)]
    good = [r for r in res if not isinstance(r, BaseException)]
    if failed and not good:
        raise failed[0]
    now = {s: q for quotes, _ in good for s, q in quotes.items() if q.get("price") is not None}
    data = {}
    for p in then:
        if q := now.get(p["symbol"]):
            is_yield = p.get("unit") == "%"
            data[p["symbol"]] = {"price": q["price"], "market_time": q.get("market_time"),
                                 "change_pct": None if is_yield else perf.pct(q["price"], p["price"]),
                                 "change_bp": (q["price"] - p["price"]) * 100 if is_yield else None}
    prov = Provenance(**market.YAHOO, timeliness=Timeliness.DELAYED, status=Status.PARTIAL if failed else Status.OK,
                      note="Current prices, compared with those of the snapshot. Commodities are continuous futures "
                           "contracts: a change of contract also moves the price.")
    if good:
        apply_meta(prov, max((m for _, m in good), key=lambda m: (m["stale"], -m["stored_at"])))
    return envelope(_tidy(data), prov, [str(f) for f in failed])
