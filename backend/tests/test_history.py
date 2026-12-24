"""Daily history: one snapshot a day of what the terminal showed, never changed afterwards."""
import asyncio
import json
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core import context, db
from app.core.context import get_cache
from app.core.http import UpstreamError
from app.providers import yahoo
from app.services import calendar, centralbanks, history, insights, macro, market, news

QUOTED_AT = 1_798_190_000
SOON = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()


class Clock:
    """Local time of the PC (Paris)."""

    def __init__(self, at: str):
        self.now = datetime.fromisoformat(f"{at}+01:00")

    def __call__(self) -> datetime:
        return self.now

    def go(self, at: str) -> None:
        self.now = datetime.fromisoformat(f"{at}+01:00")


class Web:
    """What the sources answer, and what they were asked."""

    def __init__(self):
        self.refuse = False
        self.prices: dict[str, float | None] = {}
        self.no_history: set[str] = set()
        self.short_history: set[str] = set()  # seen for cocoa: a single day
        self.macro_down: set[str] = set()
        self.macro_value = 2.5
        self.macro_delay = 0.0
        self.feeds_down = False
        self.quotes_asked: list[tuple] = []
        self.charts_asked: list[str] = []
        self.macro_asked: list[str] = []

    async def quotes(self, symbols):
        self.quotes_asked.append(tuple(symbols))
        if self.refuse:
            raise UpstreamError("yahoo", "HTTP 429 for query1.finance.yahoo.com", 429)
        return [yahoo.normalize_quote({}) | {
            "symbol": s, "name": s, "price": self.prices.get(s, 100.0), "change": 2.0, "change_pct": 2.0408,
            "previous_close": 98.0, "market_time": QUOTED_AT, "currency": "USD", "delay_minutes": 15}
            for s in symbols if self.prices.get(s, 100.0) is not None]

    async def chart(self, symbol, *_):
        self.charts_asked.append(symbol)
        if symbol in self.no_history or self.prices.get(symbol, 100.0) is None:
            raise UpstreamError("yahoo", f"no chart for {symbol}")
        closes = [100 + (i % 2) * 0.5 for i in range(1 if symbol in self.short_history else 300)]
        return {"symbol": symbol, "name": symbol, "currency": "USD", "price": 100.0, "market_time": QUOTED_AT,
                "utc_offset": 0, "bars": [{"t": QUOTED_AT - (300 - i) * 86_400, "o": c, "h": c, "l": c, "c": c, "v": 1,
                                           "a": c} for i, c in enumerate(closes)]}

    async def series(self, s, *_):
        self.macro_asked.append(s.id)
        await asyncio.sleep(self.macro_delay)
        if s.country in self.macro_down or s.id in self.macro_down:
            raise UpstreamError(s.provider, "HTTP 503")
        return {"points": [{"date": "2026-10-01", "value": 2.0}, {"date": "2026-11-01", "value": self.macro_value}],
                "source_url": "https://fred.stlouisfed.org/"}

    async def feeds(self, *_):
        if self.feeds_down:
            raise UpstreamError("rss", "no feed answered")
        return [{"title": "Fed holds interest rates as stocks rise", "url": "https://example.org/fed", "source": "CNBC",
                 "published": int(time.time()) - 600, "category": "markets", "summary": "A long text " * 40}], {}


@pytest.fixture
def web(monkeypatch):
    w = Web()

    async def economic(*_):
        return [{"type": "economic", "time": SOON, "country": "US", "title": "CPI YY, NSA", "period": "Nov",
                 "actual": None, "consensus": None, "prior": "3.1"}]

    async def none(*_):
        return []

    async def meetings():
        return [{"bank": "FED", "title": "FOMC meeting", "end": date.today().isoformat(),
                 "url": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"}], []

    async def own():
        raise AssertionError("the portfolio must not be read")

    monkeypatch.setattr(yahoo, "quotes", w.quotes)
    monkeypatch.setattr(yahoo, "chart", w.chart)
    monkeypatch.setattr(macro, "_fetch", w.series)
    monkeypatch.setattr(news, "all_feeds", w.feeds)
    monkeypatch.setattr(calendar, "economic", economic)
    monkeypatch.setattr(calendar, "earnings", none)
    monkeypatch.setattr(calendar, "own_instruments", own)
    monkeypatch.setattr(centralbanks, "meetings", meetings)
    return w


def saved() -> dict[str, dict]:
    return {r["day"]: {"taken_at": r["taken_at"], **json.loads(r["data"])}
            for r in db.get_db().query("SELECT * FROM daily_snapshots ORDER BY day")}


def forget_quotes() -> None:
    get_cache().invalidate("yq:")


def price(snap: dict, symbol: str) -> float:
    return next(p["price"] for p in snap["prices"] if p["symbol"] == symbol)


# --------------------------------------------------------------------- when a snapshot is taken

async def test_one_snapshot_a_day(web):
    clock = Clock("2026-12-25T09:31:12")
    rec = history.Recorder(clock)
    for at in ("2026-12-25T09:31:12", "2026-12-25T09:47:00", "2026-12-25T18:00:00", "2026-12-25T23:59:59"):
        clock.go(at)
        forget_quotes()
        await rec.tick()
    assert {d: s["taken_at"] for d, s in saved().items()} == {"2026-12-25": "2026-12-25T09:31:12+01:00"}
    assert len(web.quotes_asked) == len(insights.PRICE_GROUPS), "each group of quotes is asked once, never twice"


async def test_a_finished_snapshot_is_never_changed_nor_replaced(web):
    clock = Clock("2026-12-25T09:31:12")
    await history.Recorder(clock).tick()
    before = saved()
    web.prices["^GSPC"] = 50.0
    forget_quotes()
    history.save("2026-12-25", "2026-12-25T10:00:00+01:00", {"prices": [], "missing": []})
    for sql in ("UPDATE daily_snapshots SET data='{}'", "UPDATE daily_snapshots SET day='2026-12-24'",
                "INSERT OR REPLACE INTO daily_snapshots(day,taken_at,data) VALUES('2026-12-25','x','{}')"):
        with pytest.raises(sqlite3.IntegrityError):
            db.get_db().execute(sql)
    get_cache().invalidate("")  # the "Clear cache" button
    assert saved() == before


async def test_a_new_snapshot_after_midnight_when_the_terminal_stays_open(web):
    clock = Clock("2026-12-25T23:58:00")
    rec = history.Recorder(clock)
    await rec.tick()
    first = saved()["2026-12-25"]
    web.prices["^GSPC"] = 123.0
    forget_quotes()
    clock.go("2026-12-26T00:00:30")
    await rec.tick()
    assert list(saved()) == ["2026-12-25", "2026-12-26"]
    assert saved()["2026-12-25"] == first
    assert (price(saved()["2026-12-25"], "^GSPC"), price(saved()["2026-12-26"], "^GSPC")) == (100.0, 123.0)


async def test_quotes_that_arrive_after_midnight_belong_to_the_new_day(web, monkeypatch):
    clock = Clock("2026-12-25T23:59:58")

    async def slow(symbols):
        clock.go("2026-12-26T00:00:03")
        return await web.quotes(symbols)

    monkeypatch.setattr(yahoo, "quotes", slow)
    await history.Recorder(clock).tick()
    assert {d: s["taken_at"] for d, s in saved().items()} == {"2026-12-26": "2026-12-26T00:00:03+01:00"}


async def test_nothing_is_saved_when_yahoo_refuses_then_a_new_try_every_15_minutes(web):
    web.refuse = True
    clock = Clock("2026-12-25T09:00:00")
    rec = history.Recorder(clock)
    await rec.tick()
    assert saved() == {} and "429" in rec.problem
    assert web.charts_asked == [] and web.macro_asked == [], "a refusal must not be followed by other requests"
    asked = len(web.quotes_asked)
    for minute in range(1, 15):
        clock.go(f"2026-12-25T09:{minute:02}:00")
        await rec.tick()
    assert len(web.quotes_asked) == asked, "no try before 15 minutes"
    clock.go("2026-12-25T09:15:00")
    await rec.tick()
    assert len(web.quotes_asked) > asked and saved() == {}
    web.refuse = False
    clock.go("2026-12-25T09:30:00")
    await rec.tick()
    assert saved()["2026-12-25"]["taken_at"] == "2026-12-25T09:30:00+01:00"
    assert rec.problem is None


async def test_old_prices_kept_in_the_cache_are_never_taken_for_the_prices_of_the_day(web):
    await insights.briefing()  # yesterday's prices, all in the cache
    cache = get_cache()
    for k, (v, _) in list(cache._mem.items()):
        cache._mem[k] = (v, time.time() - 86_400)
    web.refuse = True
    rec = history.Recorder(Clock("2026-12-25T09:00:00"))
    await rec.tick()
    assert saved() == {} and rec.problem


async def test_one_refused_group_is_enough_to_save_nothing(web, monkeypatch):
    async def quotes(symbols):
        if "^TNX" in symbols:
            raise UpstreamError("yahoo", "HTTP 429", 429)
        return await web.quotes(symbols)

    monkeypatch.setattr(yahoo, "quotes", quotes)
    await history.Recorder(Clock("2026-12-25T09:00:00")).tick()
    assert saved() == {}


async def test_restart_on_the_same_day(web, tmp_path):
    clock = Clock("2026-12-25T09:31:12")
    first = db.Database(tmp_path / "terminal.db")
    db.set_db(first)
    context.set_cache(None)
    await history.Recorder(clock).tick()
    before, asked = saved(), len(web.quotes_asked)
    first.close()

    db.set_db(db.Database(tmp_path / "terminal.db"))
    context.set_cache(None)
    clock.go("2026-12-25T15:00:00")
    await history.Recorder(clock).tick()
    assert saved() == before and len(web.quotes_asked) == asked


# --------------------------------------------------------------------- what it holds

async def test_content(web):
    await history.Recorder(Clock("2026-12-25T09:31:12")).tick()
    snap = saved()["2026-12-25"]
    tracked = {s for g in insights.PRICE_GROUPS for s, _ in market.GROUPS[g]()}
    assert {p["symbol"] for p in snap["prices"]} == tracked
    y = next(p for p in snap["prices"] if p["symbol"] == "^TNX")
    assert (y["price"], y["change_pct"], y["change_bp"], y["unit"], y["market_time"], y["group"]) == (
        100.0, 2.0408, 200.0, "%", QUOTED_AT, "us_yields")
    assert not any("spark" in p for p in snap["prices"])
    assert snap["key"] == list(insights.KEY_FIGURES)
    assert snap["headline"]["title"] == "Markets broadly higher"
    assert {"fact", "calculation"} <= {s["kind"] for s in snap["statements"]}
    assert snap["unusual"][0]["zscore"] > 2
    assert set(snap["macro"]) == {"US", "EA", "FR"}
    cpi = next(r for r in snap["macro"]["US"] if r["id"] == "US.cpi_yoy")
    assert (cpi["value"], cpi["date"], cpi["previous"], cpi["frequency"]) == (2.5, "2026-11-01", 2.0, "M")
    assert "points" not in cpi
    assert [e["title"] for e in snap["events"]] == ["FOMC meeting", "CPI YY, NSA"]
    assert snap["events"][0]["url"].startswith("https://www.federalreserve.gov/")
    assert [(n["title"], n["url"], n["source"]) for n in snap["news"]] == [
        ("Fed holds interest rates as stocks rise", "https://example.org/fed", "CNBC")]
    assert "summary" not in snap["news"][0]
    assert snap["missing"] == []


async def test_the_portfolio_and_the_watchlist_are_left_out(web):
    d = db.get_db()
    d.execute("INSERT INTO portfolios(name) VALUES('Secret plan')")
    d.execute("INSERT INTO transactions(portfolio_id,date,symbol,type,quantity,price) "
              "VALUES(1,'2026-01-02','MC.PA','BUY',7,612.34)")
    d.kv_set("settings", "watchlist", ["SAP.DE"])
    await history.Recorder(Clock("2026-12-25T09:31:12")).tick()  # reading the portfolio would leave a note in "missing"
    text = d.one("SELECT data FROM daily_snapshots")["data"]
    assert not [x for x in ("MC.PA", "SAP.DE", "Secret", "612.34") if x in text]
    assert json.loads(text)["missing"] == []


async def test_a_missing_secondary_part_is_noted_and_the_rest_is_saved(web):
    web.macro_down = {"FR", "US.cpi_yoy"}
    web.feeds_down = True
    web.prices["HG=F"] = None
    web.no_history, web.short_history = {"^FCHI"}, {"CC=F"}
    await history.Recorder(Clock("2026-12-25T09:31:12")).tick()
    snap = saved()["2026-12-25"]
    assert price(snap, "^GSPC") == 100.0 and "HG=F" not in {p["symbol"] for p in snap["prices"]}
    assert snap["macro"]["FR"] == [] and len(snap["macro"]["EA"]) > 5
    assert "US.cpi_yoy" not in {r["id"] for r in snap["macro"]["US"]} and len(snap["macro"]["US"]) > 5
    assert snap["news"] == [] and len(snap["events"]) == 2
    notes = "\n".join(snap["missing"])
    assert "Prices: Copper" in notes
    assert "Unusual moves: not enough price history for CAC 40, Cocoa" in notes
    assert "Macro FR: no figure" in notes
    assert "Macro US: no figure for " in notes and "Macro EA" not in notes
    assert "news: " in notes


async def test_a_secondary_part_that_never_answers_does_not_block_the_snapshot(web, monkeypatch):
    async def never(*_, **__):
        await asyncio.sleep(60)

    monkeypatch.setattr(insights, "agenda", never)
    monkeypatch.setattr(history, "PART_TIMEOUT", 0.05)
    await history.Recorder(Clock("2026-12-25T09:31:12")).tick()
    snap = saved()["2026-12-25"]
    assert snap["events"] == [] and snap["news"] == []
    assert any(m.startswith("Events and headlines: no answer") for m in snap["missing"])


async def test_macro_figures_are_refreshed_before_being_saved(web):
    """The terminal first shows its last copy and refreshes it in the background: the snapshot waits for the new one."""
    await macro.dashboard("US")
    cache = get_cache()
    for k, (v, _) in list(cache._mem.items()):
        cache._mem[k] = (v, time.time() - 2 * 86_400)
    web.macro_value, web.macro_delay = 2.9, 0.05
    await history.Recorder(Clock("2026-12-25T09:31:12")).tick()
    cpi = next(r for r in saved()["2026-12-25"]["macro"]["US"] if r["id"] == "US.cpi_yoy")
    assert cpi["value"] == 2.9
    assert web.macro_asked.count("US.cpi_yoy") == 2, "once for the old copy, once to refresh it"


# --------------------------------------------------------------------- what the screen reads

def put(day: str, **data) -> None:
    history.save(day, f"{day}T09:00:00+01:00", {"prices": [], "key": [], "unusual": [], "missing": []} | data)


async def test_missed_days_are_listed_and_stay_empty(web, monkeypatch):
    from app.main import app

    put("2026-12-22", missing=["Macro FR: no figure"])
    put("2026-12-25")
    rec = history.Recorder(Clock("2026-12-26T08:00:00"))
    monkeypatch.setattr(history, "recorder", rec)
    client = TestClient(app)
    out = client.get("/api/history").json()
    assert [(d["day"], d["state"]) for d in out["days"]] == [
        ("2026-12-26", "waiting"), ("2026-12-25", "saved"), ("2026-12-24", "missed"), ("2026-12-23", "missed"),
        ("2026-12-22", "saved")]
    assert out["days"][4]["missing"] == 1 and out["days"][1]["taken_at"] == "2026-12-25T09:00:00+01:00"
    assert client.get("/api/history/2026-12-24").status_code == 404
    assert client.get("/api/history/nonsense").status_code == 404
    assert client.get("/api/history/2026-12-25").json()["taken_at"] == "2026-12-25T09:00:00+01:00"
    await rec.tick()  # today's snapshot; the two missed days are not made up afterwards
    assert list(saved()) == ["2026-12-22", "2026-12-25", "2026-12-26"]


async def test_the_screen_can_say_why_today_is_waiting(web):
    web.refuse = True
    rec = history.Recorder(Clock("2026-12-25T09:00:00"))
    await rec.tick()
    out = rec.overview()
    assert [d["state"] for d in out["days"]] == ["waiting"]
    assert "429" in out["problem"] and out["next_try"] == "2026-12-25T09:15:00+01:00"


async def test_gap_since_the_snapshot_in_percent_and_in_basis_points_for_yields(web):
    await history.Recorder(Clock("2026-12-25T09:31:12")).tick()
    web.prices |= {"^GSPC": 105.0, "^TNX": 100.15, "^VIX": None}
    forget_quotes()
    web.no_history = {"^VIX"}
    get_cache().invalidate("yc:")
    web.quotes_asked.clear()
    env = await history.since("2026-12-25")
    now = env["data"]
    assert now["^GSPC"] | {"market_time": 0} == {"price": 105.0, "market_time": 0, "change_pct": 5.0, "change_bp": None}
    assert now["^TNX"]["change_bp"] == pytest.approx(15.0) and now["^TNX"]["change_pct"] is None
    assert "^VIX" not in now
    await market.monitor("indices")
    assert len(web.quotes_asked) == len(set(web.quotes_asked)), "same copy of the quotes as the market panels"


def test_an_update_of_the_terminal_keeps_every_table(tmp_path, monkeypatch):
    """A database made by an older version (without the history) keeps its data, then keeps the snapshots."""
    path = tmp_path / "terminal.db"
    monkeypatch.setattr(db, "HISTORY_SCHEMA", "")
    old = db.Database(path)
    old.execute("INSERT INTO portfolios(name) VALUES('Mine')")
    old.kv_set("settings", "watchlist", ["AAPL"])
    dump = [ln for ln in old._conn.iterdump()]
    old.close()
    monkeypatch.undo()
    new = db.Database(path)
    assert [ln for ln in new._conn.iterdump() if "daily_snapshots" not in ln] == dump
    new.execute("INSERT INTO daily_snapshots(day,taken_at,data) VALUES('2026-12-25','x','{}')")
    new.close()
    again = db.Database(path)
    assert again.one("SELECT COUNT(*) n FROM daily_snapshots")["n"] == 1
    again.close()
