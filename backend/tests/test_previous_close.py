"""Some Yahoo index quotes keep the close of the session before the last one: their day change covers two sessions."""
from datetime import datetime, timezone

import pytest

from app.core.http import UpstreamError
from app.providers import yahoo
from app.services import equity, market

CET, SYDNEY = 3600, 11 * 3600
STOXX = {"2026-12-21": 6160.2598, "2026-12-22": 6173.0298, "2026-12-23": 6241.5, "2026-12-24": 6257.1899}  # real closes


def ts(day: str, hour: int, minute: int = 0) -> int:
    return int(datetime.fromisoformat(f"{day}T{hour:02}:{minute:02}:00").replace(tzinfo=timezone.utc).timestamp())


def quote(price, previous, at=ts("2026-12-24", 17), symbol="^STOXX50E", typ="INDEX", **more):
    return yahoo.normalize_quote({}) | {
        "symbol": symbol, "type": typ, "price": price, "previous_close": previous, "change": price - previous,
        "change_pct": (price / previous - 1) * 100, "market_time": at, **more}


def history(closes, offset=CET, hour=8):
    return {"utc_offset": offset, "bars": [{"t": ts(d, hour), "c": c} for d, c in closes.items()]}


def without(day):
    return {d: c for d, c in STOXX.items() if d != day}


def test_change_over_two_sessions_is_brought_back_to_one():
    """Euro Stoxx 50 on 24 December 2026: Yahoo said +1.36%, from the close of the 22nd."""
    late = quote(6257.19, 6173.03)
    assert late["change_pct"] == pytest.approx(1.3634, abs=1e-4)
    q = market.fix_previous_close(late, history(STOXX))
    assert q["previous_close"] == 6241.5
    assert q["change"] == pytest.approx(15.69)
    assert q["change_pct"] == pytest.approx(0.2514, abs=1e-4)
    assert {k: v for k, v in q.items() if k not in ("previous_close", "change", "change_pct")} == \
           {k: v for k, v in late.items() if k not in ("previous_close", "change", "change_pct")}


def test_right_quote_is_left_alone():
    right = quote(6257.19, 6241.5)
    assert market.fix_previous_close(right, history(STOXX)) is right


def test_right_change_is_kept_when_only_the_previous_close_field_is_old():
    """Hang Seng, same day: the field is the close of the 21st, but the change does start from the 23rd."""
    hsi = quote(22697.41, 22593.49, ts("2026-12-24", 4), "^HSI") | {"previous_close": 22214.8}
    closes = {"2026-12-21": 22214.8008, "2026-12-22": 22230.6797, "2026-12-23": 22593.4902, "2026-12-24": 22697.4102}
    assert market.fix_previous_close(hsi, history(closes, 8 * 3600, 1)) is hsi
    del closes["2026-12-23"]  # with a hole, the old field looks like the session before the last one
    assert market.fix_previous_close(hsi, history(closes, 8 * 3600, 1)) is hsi


def test_holidays_and_weekends_are_not_sessions():
    """Monday 28 December: the last session is Thursday the 24th (Christmas, then the weekend)."""
    closes, at = {**STOXX, "2026-12-28": 6300.0}, ts("2026-12-28", 10)
    right = quote(6300.0, 6257.19, at)
    assert market.fix_previous_close(right, history(closes)) is right
    assert market.fix_previous_close(quote(6300.0, 6241.5, at), history(closes))["previous_close"] == 6257.1899


def test_holiday_with_a_refreshed_time_stamp_is_not_a_new_session():
    """Closed on the 25th, but the last price (of the 24th) carries that date: its change is the one of the 24th."""
    q = quote(6257.19, 6241.5, ts("2026-12-25", 17))
    assert market.fix_previous_close(q, history(STOXX)) is q
    assert market.fix_previous_close(q, history({**STOXX, "2026-12-25": 6257.1899})) is q


def test_sessions_are_dated_in_the_exchange_time_zone():
    """Sydney opens at 23:00 UTC the day before: in UTC dates, the right close would look one session too old."""
    closes = {"2026-12-20": 8875.3, "2026-12-21": 8890.6, "2026-12-22": 8968.5, "2026-12-23": 9026.9}  # 21st to 24th
    at = ts("2026-12-24", 4, 46)
    right = quote(9026.9, 8968.5, at, "^AXJO")
    assert market.fix_previous_close(right, history(closes, SYDNEY, 23)) is right
    assert market.fix_previous_close(quote(9026.9, 8890.6, at), history(closes, SYDNEY, 23))["previous_close"] == 8968.5


@pytest.mark.parametrize("h", [
    history(without("2026-12-24")),  # not up to date: nothing proves that the 23rd is the last session
    history(without("2026-12-23")), history(without("2026-12-22")),  # the close to compare with is missing
    history({"2026-12-24": 6257.1899}), history({}), history(STOXX, offset=None),
], ids=["day of the price", "last session", "session before", "one bar", "empty", "time zone unknown"])
def test_incomplete_history_changes_nothing(h):
    late = quote(6257.19, 6173.03)
    assert market.fix_previous_close(late, h) is late


@pytest.mark.parametrize("missing", ["price", "change", "market_time"])
def test_incomplete_quote_changes_nothing(missing):
    q = quote(6257.19, 6173.03) | {missing: None}
    assert market.fix_previous_close(q, history(STOXX)) is q


@pytest.mark.parametrize("previous", [6173.03 * 1.001, 6160.26], ids=["unknown close", "older session"])
def test_other_differences_are_left_alone(previous):
    q = quote(6257.19, previous)
    assert market.fix_previous_close(q, history(STOXX)) is q


# ------------------------------------------------------------------------------- where it is applied
@pytest.fixture
def upstream(monkeypatch):
    asked: list[str] = []

    async def quotes(symbols):
        return [quote(6257.19, 6173.03, symbol=s, typ="INDEX" if s.startswith("^") else "EQUITY") for s in symbols]

    async def chart(symbol, *_):
        asked.append(symbol)
        if symbol == "^DOWN":
            raise UpstreamError("yahoo", "no chart")
        return history(STOXX)

    monkeypatch.setattr(yahoo, "quotes", quotes)
    monkeypatch.setattr(yahoo, "chart", chart)
    return asked


async def test_quotes_of_indices_are_checked_at_no_cost_for_the_others(upstream):
    q, _ = await market.get_quotes(["^STOXX50E", "^DOWN", "AAPL"])
    assert q["^STOXX50E"]["change_pct"] == pytest.approx(0.2514, abs=1e-4)
    assert q["^DOWN"]["change_pct"] == q["AAPL"]["change_pct"] == pytest.approx(1.3634, abs=1e-4)
    assert "AAPL" not in upstream  # no price history requested for each share of a list


async def test_company_page_of_an_index_shows_the_same_change(upstream, monkeypatch):
    async def summary(*_):
        return {"price": {"symbol": "^STOXX50E", "quoteType": "INDEX", "regularMarketPrice": 6257.19,
                          "regularMarketChange": 84.16, "regularMarketChangePercent": 0.0136335,
                          "regularMarketTime": ts("2026-12-24", 17)}}

    async def none(*_):
        raise UpstreamError("yahoo", "no statements")

    monkeypatch.setattr(yahoo, "quote_summary", summary)
    monkeypatch.setattr(yahoo, "fundamentals", none)
    d = (await equity.profile("^STOXX50E"))["data"]
    assert d["change"] == pytest.approx(15.69) and d["change_pct"] == pytest.approx(0.2514, abs=1e-4)
