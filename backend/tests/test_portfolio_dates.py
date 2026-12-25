"""Portfolio: every price and exchange rate counts on the date of its own session.

Yahoo stamps a daily bar at the opening of the session. In UTC, Sydney (in its summer) and currencies (in the
European summer) open on the day before: read in UTC, their bars were one day early."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.analytics import perf
from app.services import portfolio as svc

OPEN = {"sydney": 10, "new_york": 9.5, "currencies": 0}  # local time


def offset(place: str, day: str) -> int:
    month = int(day[5:7])
    if place == "sydney":
        return 10 if 4 <= month <= 9 else 11
    return (-4 if 4 <= month <= 10 else -5) if place == "new_york" else (1 if 4 <= month <= 10 else 0)


def bars(place: str, closes: dict[str, float]) -> dict:
    """Like Yahoo: bars stamped at the local opening, with the UTC offset of the latest one."""
    ts = {d: int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp() + (OPEN[place] - offset(place, d)) * 3600) for d in closes}
    return {"bars": [{"t": ts[d], "c": closes[d]} for d in sorted(closes)], "utc_offset": offset(place, max(closes)) * 3600,
            "price": closes[max(closes)], "instrument_type": "EQUITY"}


def buy(day, symbol, q, p, cur):
    return {"date": day, "type": "BUY", "symbol": symbol, "quantity": q, "price": p, "fees": 0, "currency": cur}


@pytest.fixture
def world(monkeypatch):
    def make(base, txs, markets, benchmark="BENCH"):
        """markets: symbol -> (place, currency, {session: close})"""
        async def history(symbol, range_="2y", interval="1d"):
            if symbol not in markets:
                raise RuntimeError("no data")
            place, cur, closes = markets[symbol]
            return {**bars(place, closes), "currency": cur}, {}

        async def quotes(symbols):
            return {s: {"symbol": s, "currency": markets[s][1], "price": markets[s][2][max(markets[s][2])], "type": "EQUITY"} for s in symbols}, {}

        async def profiles(symbols):
            return {}

        monkeypatch.setattr(svc, "get_history", history)
        monkeypatch.setattr(svc, "get_quotes", quotes)
        monkeypatch.setattr(svc, "_profiles", profiles)
        pid = svc.create_portfolio("Trial", base, benchmark)["id"]
        svc.add_transactions(pid, txs)
        return pid
    return make


def test_the_bars_of_these_tests_are_a_day_early_in_utc():
    first = {p: datetime.fromtimestamp(bars(p, {d: 1})["bars"][0]["t"], tz=timezone.utc).isoformat()[:16]
             for p, d in (("sydney", "2026-01-06"), ("currencies", "2026-07-08"), ("new_york", "2026-07-08"))}
    assert first == {"sydney": "2026-01-05T23:00", "currencies": "2026-07-07T23:00", "new_york": "2026-07-08T13:30"}


async def test_cost_of_a_summer_purchase_uses_the_rate_of_that_day(world):
    rates = {"2026-07-07": 0.90, "2026-07-08": 0.80, "2026-07-09": 0.70, "2026-07-10": 0.60}
    pid = world("EUR", [buy("2026-07-08", "AAA", 10, 100, "USD")],
                {"AAA": ("new_york", "USD", {"2026-07-08": 100, "2026-07-10": 100}), "USDEUR=X": ("currencies", "EUR", rates)})
    p = (await svc.valuation(pid))["data"]["positions"][0]
    assert p["cost_base"] == pytest.approx(800)  # 10 x 100 USD x 0.80; the 0.70 of the next day gave 700
    assert p["unrealized_base"] == pytest.approx(600 - 800)


async def test_value_and_performance_use_the_rate_of_each_day(world):
    rates = {"2026-07-07": 0.90, "2026-07-08": 0.80, "2026-07-09": 0.88, "2026-07-10": 0.88}
    closes = {"2026-07-08": 100, "2026-07-09": 100, "2026-07-10": 100}
    pid = world("EUR", [buy("2026-07-08", "AAA", 10, 100, "USD")],
                {"AAA": ("new_york", "USD", closes), "USDEUR=X": ("currencies", "EUR", rates), "BENCH": ("new_york", "USD", closes)})
    d = (await svc.analytics(pid))["data"]
    assert d["days"] == sorted(closes)
    assert d["value"] == pytest.approx([800, 880, 880])
    assert d["index"] == pytest.approx([100, 110, 110])
    assert d["benchmark"] == pytest.approx([100, 110, 110])  # same currency, flat price


async def test_sydney_purchase_and_benchmark_start_on_their_own_session(world):
    share = {"2026-01-05": 10, "2026-01-06": 11, "2026-01-07": 12.1, "2026-01-08": 12.1}
    index = {"2026-01-05": 100, "2026-01-06": 200, "2026-01-07": 210, "2026-01-08": 231}
    pid = world("AUD", [buy("2026-01-06", "AAA.AX", 10, 11, "AUD")],
                {"AAA.AX": ("sydney", "AUD", share), "BENCH": ("sydney", "AUD", index)})
    d = (await svc.analytics(pid))["data"]
    assert d["days"] == ["2026-01-06", "2026-01-07", "2026-01-08"]
    assert d["value"] == pytest.approx([110, 121, 121])
    assert d["index"] == pytest.approx([100, 110, 110])  # the +10% of 7 January was lost
    assert d["benchmark"] == pytest.approx([100, 105, 115.5])


def walk(days, seed):
    out, px, x = {}, 100.0, seed
    for d in days:
        x = (x * 1103515245 + 12345) % 2**31
        px *= 1 + (x / 2**31 - 0.5) * 0.04
        out[d] = px
    return out


async def test_risk_of_a_sydney_portfolio_counts_every_session_even_mondays(world):
    end = date(2026, 12, 23)
    days = sorted(d.isoformat() for d in (end - timedelta(days=i) for i in range(560)) if d.weekday() < 5)
    share, usa = walk(days, 1), walk(days, 1)  # the same moves on the same dates
    pid = world("AUD", [buy(days[0], "AAA.AX", 10, share[days[0]], "AUD"), buy(days[0], "USA", 10, usa[days[0]], "AUD")],
                {"AAA.AX": ("sydney", "AUD", share), "USA": ("new_york", "AUD", usa), "BENCH": ("new_york", "AUD", usa)})
    d = (await svc.analytics(pid))["data"]
    assert d["correlation"]["matrix"][0][1] == pytest.approx(1)
    assert d["risk"]["beta"] == pytest.approx(1)
    assert d["risk"]["volatility"] == pytest.approx(perf.annualized_vol([share[x] for x in days[-253:]], 252))
