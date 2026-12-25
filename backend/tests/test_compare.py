"""Compare panel: rolling volatility and correlation, on the sessions common to every asset."""
import math
from datetime import datetime, timezone

import pytest

from app.analytics import perf
from app.services import market

DAY = 86_400
T0 = int(datetime(2026, 6, 1, tzinfo=timezone.utc).timestamp())  # a Monday


def from_returns(rets, start=100.0):
    """Closes whose daily log returns are exactly those given, in percent."""
    out = [start]
    for r in rets:
        out.append(out[-1] * math.exp(r / 100))
    return out


# ------------------------------------------------------------------ calculations, checked by hand
def test_rolling_volatility_by_hand():
    # returns +1, -1, +1 %: mean 1/3; squared gaps 4/9 + 16/9 + 4/9 = 24/9; / (3-1) = 4/3; deviation = 1.154701 %
    # annualised: 1.154701 x sqrt(252) = 1.154701 x 15.874508 = 18.3303 %
    v = perf.rolling_vol(from_returns([1, -1, 1, 0]), 3)
    assert v[:3] == [None, None, None]
    assert v[3] == pytest.approx(18.3303, abs=1e-3)
    # next window -1, +1, 0: mean 0; (1 + 1 + 0) / 2 = 1; deviation 1 % -> 15.8745 %
    assert v[4] == pytest.approx(15.8745, abs=1e-3)
    # 7 days a week: 1 % x sqrt(365) = 19.1050 %
    assert perf.rolling_vol(from_returns([1, -1, 1, 0]), 3, 365)[4] == pytest.approx(19.1050, abs=1e-3)


def test_rolling_correlation_by_hand():
    # (1, 2, 3) and (1, 3, 2): gaps to the mean (-1, 0, 1) and (-1, 1, 0); product 1; / (sqrt(2) x sqrt(2)) = 0.5
    a, b = from_returns([1, 2, 3]), from_returns([1, 3, 2])
    c = perf.rolling_corr(a, b, 3)
    assert c[:3] == [None, None, None]
    assert c[3] == pytest.approx(0.5, abs=1e-6)
    assert perf.rolling_corr(a, from_returns([2, 4, 6]), 3)[3] == pytest.approx(1)
    assert perf.rolling_corr(a, from_returns([3, 2, 1]), 3)[3] == pytest.approx(-1)


def test_nothing_before_the_window_is_complete():
    closes = from_returns([1, -1] * 14 + [1])  # 29 returns
    assert perf.rolling_vol(closes, 30) == [None] * 30
    assert perf.rolling_corr(closes, closes, 30) == [None] * 30
    closes = from_returns([1, -1] * 15)  # 30 returns: only the last point
    assert [v is not None for v in perf.rolling_vol(closes, 30)] == [False] * 30 + [True]
    assert perf.rolling_vol([], 30) == [] and perf.rolling_corr([], [], 30) == []


def test_correlation_with_a_price_that_does_not_move_is_undefined():
    flat, moving = [50.0] * 5, from_returns([1, -1, 2, 1])
    assert perf.rolling_corr(flat, moving, 3) == [None] * 5
    assert perf.rolling_vol(flat, 3)[3:] == [0, 0]


# ------------------------------------------------------------------ dates of the sessions
def test_sessions_are_dated_in_the_calendar_of_the_exchange():
    # Sydney opens at 10:00 = 23:00 UTC the day before in summer time (UTC+11), 00:00 UTC in winter time (UTC+10)
    def at(*d):
        return int(datetime(*d, tzinfo=timezone.utc).timestamp())

    def day(*d):
        return at(*d) // DAY

    sydney = [{"t": at(2026, 6, 25)}, {"t": at(2026, 12, 21, 23)}, {"t": at(2026, 12, 24, 4, 46)}]
    want = [day(2026, 6, 25), day(2026, 12, 22), day(2026, 12, 24)]
    assert perf.session_days(sydney, 39_600) == want
    # currencies: midnight in London = 23:00 UTC the day before in summer, read in winter (UTC+0) or in summer (UTC+1)
    fx = [{"t": at(2026, 7, 1, 23)}, {"t": at(2026, 12, 23)}, {"t": at(2026, 12, 24)}]
    assert perf.session_days(fx, 0) == [day(2026, 7, 2), day(2026, 12, 23), day(2026, 12, 24)]
    fx = [{"t": at(2026, 1, 5)}, {"t": at(2026, 7, 1, 23)}, {"t": at(2026, 7, 2, 23)}]
    assert perf.session_days(fx, 3_600) == [day(2026, 1, 5), day(2026, 7, 2), day(2026, 7, 3)]
    # the bar of the day can be stamped at the latest trade: 23:30 UTC is still the same day for a crypto
    assert perf.session_days([{"t": at(2026, 7, 2)}, {"t": at(2026, 7, 3, 23, 30)}], 0) == [day(2026, 7, 2), day(2026, 7, 3)]


# ------------------------------------------------------------------ service
def weekdays(n):
    return [d for d in range(n * 2) if (d % 7) < 5][:n]


def hist(days, closes, *, kind="EQUITY", hour=14, offset=0, name="X"):
    return {"bars": [{"t": T0 + d * DAY + hour * 3600, "c": c} for d, c in zip(days, closes)], "name": name,
            "instrument_type": kind, "utc_offset": offset, "currency": "USD"}


@pytest.fixture
def histories(monkeypatch):
    table: dict = {}

    async def get_history(symbol, range_="1y", interval="1d"):
        h = table[symbol]
        if isinstance(h, Exception):
            raise h
        return h, {}

    monkeypatch.setattr(market, "get_history", get_history)
    return table


WAVE = [1, -1, 2, 0, -2, 1.5, -0.5]


def path(n, shift=0):
    return from_returns([WAVE[(i + shift) % 7] for i in range(n - 1)])


async def test_rolling_view_uses_only_the_sessions_common_to_all(histories):
    days = weekdays(40)
    histories["AAA"] = hist(days, path(40))
    holes = [d for d in days if d not in (days[10], days[20])]
    histories["BBB"] = hist(holes, path(38, 2))
    d = (await market.compare(["AAA", "BBB"], "1y", 30))["data"]
    r = d["rolling"]
    assert len(d["dates"]) == 38 and T0 + days[10] * DAY not in d["dates"]
    assert (r["window"], r["periods"], r["returns"], r["reference"]) == (30, 252, 37, "AAA")
    assert list(r["vol"]) == ["AAA", "BBB"] and list(r["corr"]) == ["BBB"]
    for s in (r["vol"]["AAA"], r["vol"]["BBB"], r["corr"]["BBB"]):
        assert len(s) == 38 and s[:30] == [None] * 30 and None not in s[30:]
    closes = [c for x, c in zip(days, path(40)) if x in holes]  # the return over a hole spans both sides of it
    assert r["vol"]["AAA"][-1] == pytest.approx(perf.annualized_vol(closes[-31:]), abs=1e-3)


async def test_window_longer_than_the_history_gives_no_point(histories):
    days = weekdays(60)
    histories["AAA"], histories["BBB"] = hist(days, path(60)), hist(days, path(60, 3))
    r = (await market.compare(["AAA", "BBB"], "3mo", 90))["data"]["rolling"]
    assert r["returns"] == 59
    assert set(r["vol"]["AAA"]) == {None} and set(r["corr"]["BBB"]) == {None}


async def test_correlation_never_changes_reference_silently(histories):
    days = weekdays(40)
    histories.update({"AAA": RuntimeError("no data"), "BBB": hist(days, path(40)), "CCC": hist(days, path(40, 1))})
    e = await market.compare(["AAA", "BBB", "CCC"], "1y", 30)
    r = e["data"]["rolling"]
    assert r["reference"] is None and r["corr"] == {}
    assert list(r["vol"]) == ["BBB", "CCC"]
    assert any(x.startswith("AAA") for x in e["errors"])


async def test_days_a_year_365_only_when_everything_trades_every_day(histories):
    every, week = list(range(80)), weekdays(40)
    histories["BTC"] = hist(every, path(80), kind="CRYPTOCURRENCY", hour=0)
    histories["ETH"] = hist(every, path(80, 1), kind="CRYPTOCURRENCY", hour=0)
    histories["AAA"] = hist(week, path(40))
    d = (await market.compare(["BTC", "ETH"], "3mo", 30))["data"]
    assert d["rolling"]["periods"] == 365
    assert d["stats"]["BTC"]["vol"] == pytest.approx(perf.annualized_vol(path(80), 365))  # same rule in the table
    d = (await market.compare(["BTC", "AAA"], "3mo", 30))["data"]
    assert d["rolling"]["periods"] == 252 and len(d["dates"]) == 40


async def test_sydney_and_new_york_sessions_of_the_same_day_match(histories):
    days = weekdays(40)
    histories["US"] = hist(days, path(40))
    histories["AU"] = hist([d - 1 for d in days], path(40), hour=23, offset=39_600)  # same moves, opening the UTC day before
    d = (await market.compare(["US", "AU"], "3mo", 30))["data"]
    assert len(d["dates"]) == 40
    assert d["rolling"]["corr"]["AU"][-1] == pytest.approx(1)


async def test_without_a_window_the_answer_is_unchanged(histories):
    histories["AAA"] = hist(weekdays(40), path(40))
    assert "rolling" not in (await market.compare(["AAA"], "1y"))["data"]


def test_api_accepts_30_or_90_sessions_only():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    assert client.get("/api/market/compare?symbols=AAA&window=45").status_code == 400
    assert client.get("/api/market/compare?symbols=AAA&window=90").status_code == 200


async def test_negative_price_gives_no_figure_and_no_crash(histories):
    # WTI crude closed at -37.63 on 20 April 2020: no return can be computed on that day nor on the next one
    days, oil = weekdays(80), path(80)
    oil[20] = -37.63
    histories["AAA"], histories["OIL"] = hist(days, path(80, 1)), hist(days, oil)
    d = (await market.compare(["AAA", "OIL"], "10y", 30))["data"]
    vol, corr = d["rolling"]["vol"]["OIL"], d["rolling"]["corr"]["OIL"]
    assert set(vol[:51]) == {None} and set(corr[:51]) == {None}  # first window without either return: 22 to 51
    assert None not in vol[51:] and None not in corr[51:]
    assert len(d["correlation"]["matrix"]) == 2
    assert None not in d["rolling"]["vol"]["AAA"][30:]
