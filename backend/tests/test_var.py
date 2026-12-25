"""Portfolio: possible 1-day loss (historical VaR), on trial portfolios kept in a database in memory."""
from datetime import datetime, timezone

import pytest

from app.analytics import var
from app.services import portfolio as svc

DAY = 86_400
NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)  # a Friday
TODAY = int(NOW.timestamp()) // DAY


# ------------------------------------------------------------------ calculation, checked by hand
def test_var_and_average_loss_beyond_by_hand():
    # 100 sessions: losses of 10, 9, ... 1 %, then 90 sessions at +1 %
    rets = [-x / 100 for x in range(1, 11)] + [0.01] * 90
    # 95 %: 5 sessions may be worse (10, 9, 8, 7, 6) -> VaR = 5 %, average of the five = 8 %
    assert var.tail(rets, 95) == {"level": 95, "var": pytest.approx(0.05), "beyond": pytest.approx(0.08), "days_beyond": 5}
    # 99 %: 1 session may be worse (10) -> VaR = 9 %, average = 10 %
    assert var.tail(rets, 99) == {"level": 99, "var": pytest.approx(0.09), "beyond": pytest.approx(0.10), "days_beyond": 1}


@pytest.mark.parametrize("n,at95,at99", [(250, 12, 2), (300, 15, 3), (499, 24, 4), (500, 25, 5)])
def test_number_of_worse_sessions_never_exceeds_the_level(n, at95, at99):
    rets = [-i / 10_000 for i in range(n)]
    assert var.tail(rets, 95)["days_beyond"] == at95 and var.tail(rets, 99)["days_beyond"] == at99
    assert sum(-r > var.tail(rets, 95)["var"] for r in rets) == at95


def test_a_position_that_only_rises_has_no_loss():
    assert var.tail([0.0001] * 300, 95) == {"level": 95, "var": 0, "beyond": 0, "days_beyond": 15}


def test_returns_use_common_days_and_weights():
    prices = {"A": {1: 100.0, 2: 110.0, 3: 99.0, 4: 99.0}, "B": {1: 50.0, 3: 55.0, 4: 44.0}}
    days, rets = var.portfolio_returns(prices, {"A": 0.6, "B": 0.4})
    assert days == [1, 3, 4]
    # day 3 against day 1: 0.6 x (99/100 - 1) + 0.4 x (55/50 - 1) = -0.006 + 0.04 = 0.034 ; day 4: 0.4 x -0.20 = -0.08
    assert rets == [pytest.approx(0.034), pytest.approx(-0.08)]


def test_conversion_uses_the_rate_of_the_day_or_the_last_one_before():
    # Saturday (12) uses Friday's rate (11); nothing before the first rate, nor with a rate more than a week old
    assert var.in_base({9: 10.0, 10: 10.0, 11: 10.0, 12: 10.0, 30: 10.0}, {10: 0.8, 11: 0.9}) == {
        10: pytest.approx(8), 11: pytest.approx(9), 12: pytest.approx(9)}
    assert var.in_base({9: 10.0}, None) == {9: 10.0}


# ------------------------------------------------------------------ service
def weekdays(n, end=TODAY - 1):
    """The last n Mondays-Fridays up to ``end`` included."""
    out, d = [], end
    while len(out) < n:
        if datetime.fromtimestamp(d * DAY, tz=timezone.utc).weekday() < 5:
            out.append(d)
        d -= 1
    return out[::-1]


def hist(days, rets, *, currency="EUR", start=100.0, hour=8, offset=0):
    closes = [start]
    for r in rets:
        closes.append(closes[-1] * (1 + r))
    assert len(closes) == len(days)
    return {"bars": [{"t": d * DAY + hour * 3600, "c": c} for d, c in zip(days, closes)], "currency": currency,
            "utc_offset": offset, "price": closes[-1]}


LOSSES = [0.0] * 301
for _i in range(20):
    LOSSES[10 + 13 * _i] = -(_i + 1) / 100  # 20 falls of 1 to 20 %, on days apart from each other
FALLS = LOSSES[1:]  # 300 returns


@pytest.fixture
def world(monkeypatch):
    w = {"quotes": {}, "hist": {}, "asked": []}

    async def quotes(symbols):
        return {s: w["quotes"][s] for s in symbols if s in w["quotes"]}, {}

    async def history(symbol, range_="1y", interval="1d"):
        w["asked"].append((symbol, range_))
        h = w["hist"].get(symbol)
        if h is None:
            raise RuntimeError("no data")
        return h, {}

    async def profiles(symbols):
        return {}

    monkeypatch.setattr(svc, "get_quotes", quotes)
    monkeypatch.setattr(svc, "get_history", history)
    monkeypatch.setattr(svc, "_profiles", profiles)
    monkeypatch.setattr(svc, "_now", lambda: NOW.timestamp())

    def portfolio(*positions, base="EUR"):
        """positions: (symbol, value in its currency, currency, history or None, live price known)"""
        pid = svc.create_portfolio("Trial", base)["id"]
        for sym, value, cur, h, priced in positions:
            svc.add_transactions(pid, [{"date": "2026-01-05", "symbol": sym, "type": "BUY", "quantity": value / 100,
                                        "price": 100, "currency": {"GBp": "GBP"}.get(cur, cur)}])
            if priced:
                w["quotes"][sym] = {"price": 100.0 * (100 if cur == "GBp" else 1), "currency": cur, "type": "EQUITY"}
            if h:
                w["hist"][sym] = h
        return pid

    w["portfolio"] = portfolio
    return w


async def test_var_of_a_portfolio_by_hand(world):
    # 3,000 EUR of AAA (20 falls of 1 to 20 %) and 1,000 EUR of BBB (never moves): weights 75 % / 25 %, 300 sessions
    d = weekdays(301)
    pid = world["portfolio"](("AAA", 3000, "EUR", hist(d, FALLS), True), ("BBB", 1000, "EUR", hist(d, [0] * 300), True))
    env = await svc.value_at_risk(pid)
    r = env["data"]
    assert (r["available"], r["value"], r["returns"], r["base_currency"], r["portfolio_id"]) == (True, pytest.approx(4000), 300, "EUR", pid)
    at95, at99 = r["levels"]
    # 95 %: 15 worse sessions (20 to 6 %) -> 5 % x 0.75 = 3.75 % = 150 EUR ; average 13 % x 0.75 = 9.75 % = 390 EUR
    assert (at95["var_pct"], at95["var_amount"]) == (pytest.approx(3.75), pytest.approx(150))
    assert (at95["beyond_pct"], at95["beyond_amount"], at95["days_beyond"]) == (pytest.approx(9.75), pytest.approx(390), 15)
    # 99 %: 3 worse sessions (20, 19, 18 %) -> 17 % x 0.75 = 12.75 % = 510 EUR ; average 19 % x 0.75 = 14.25 % = 570 EUR
    assert (at99["var_pct"], at99["var_amount"]) == (pytest.approx(12.75), pytest.approx(510))
    assert (at99["beyond_pct"], at99["beyond_amount"], at99["days_beyond"]) == (pytest.approx(14.25), pytest.approx(570), 3)
    assert r["last"] == "2026-12-24" and r["first"] == datetime.fromtimestamp(d[0] * DAY, tz=timezone.utc).date().isoformat()
    assert env["provenance"]["as_of"].startswith("2026-12-24") and "Yahoo Finance" in env["provenance"]["source"]
    assert {x for x in world["asked"] if x[1] == "2y"} >= {("AAA", "2y"), ("BBB", "2y")}


async def test_todays_unfinished_session_is_not_used(world):
    d = weekdays(301) + [TODAY]
    pid = world["portfolio"](("AAA", 1000, "EUR", hist(d, FALLS + [-0.5]), True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["returns"] == 300 and r["last"] == "2026-12-24"
    assert r["levels"][1]["beyond_pct"] == pytest.approx(19)


async def test_returns_are_converted_on_the_same_day(world):
    # the share moves in dollars exactly against the dollar: in euros it never moves, provided that both are read on
    # the same date. Currencies open at midnight in London, i.e. 23:00 UTC the day before in summer.
    d = weekdays(301)
    share = hist(d, FALLS, currency="USD", hour=15, offset=-18_000)
    fx = {"bars": [{"t": x * DAY - (3600 if 90 < datetime.fromtimestamp(x * DAY, tz=timezone.utc).timetuple().tm_yday < 298 else 0),
                    "c": 90 / b["c"]} for x, b in zip(d, share["bars"])], "currency": "EUR", "utc_offset": 0, "price": 0.9}
    world["hist"]["USDEUR=X"] = fx
    pid = world["portfolio"](("AAA", 1000, "USD", share, True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["value"] == pytest.approx(900)
    assert r["levels"][0]["beyond_pct"] == pytest.approx(0, abs=1e-9)


async def test_currency_moves_count_as_losses(world):
    d = weekdays(301)
    world["hist"]["GBPEUR=X"] = hist(d, FALLS, start=1.2, hour=0)
    pid = world["portfolio"](("SHEL.L", 1000, "GBp", hist(d, [0] * 300, currency="GBp"), True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["levels"][0]["var_pct"] == pytest.approx(5)  # the price does not move, the pound does


async def test_history_too_short_gives_no_figure(world):
    d = weekdays(200)
    r = (await svc.value_at_risk(world["portfolio"](("NEW", 1000, "EUR", hist(d, [0.01] * 199), True))))
    assert r["data"]["available"] is False and r["data"]["levels"] == []
    assert "NEW" in r["data"]["reason"] and "200 sessions" in r["data"]["reason"] and "251" in r["data"]["reason"]
    assert r["provenance"]["status"] == "unavailable"


async def test_important_missing_position_gives_no_figure(world):
    d = weekdays(301)
    pid = world["portfolio"](("AAA", 9000, "EUR", hist(d, FALLS), True), ("ZZZ", 1000, "EUR", None, True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["available"] is False and r["levels"] == []
    assert "ZZZ (10.0%)" in r["reason"] and "no price history" in r["reason"] and "5%" in r["reason"]


async def test_small_missing_position_is_left_out_and_named(world):
    d = weekdays(301)
    pid = world["portfolio"](("AAA", 9700, "EUR", hist(d, FALLS), True), ("ZZZ", 300, "EUR", None, True))
    env = await svc.value_at_risk(pid)
    r = env["data"]
    assert r["available"] is True and r["value"] == pytest.approx(9700)
    assert r["levels"][0]["var_pct"] == pytest.approx(5)  # weights of what is left
    assert r["left_out"] == [{"symbol": "ZZZ", "weight": pytest.approx(3), "reason": "no price history"}]
    assert env["provenance"]["status"] == "partial"


async def test_several_small_missing_positions_add_up(world):
    d = weekdays(301)
    pid = world["portfolio"](("AAA", 9400, "EUR", hist(d, FALLS), True), ("YYY", 300, "EUR", None, True), ("ZZZ", 300, "EUR", None, True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["available"] is False and "YYY (3.0%)" in r["reason"] and "ZZZ (3.0%)" in r["reason"]


async def test_position_without_price_is_weighed_at_its_cost(world):
    d = weekdays(301)
    pid = world["portfolio"](("AAA", 9000, "EUR", hist(d, FALLS), True), ("ZZZ", 1000, "EUR", hist(d, FALLS), False))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["available"] is False and "ZZZ (10.0%): no current price" in r["reason"]


async def test_position_of_unknown_value_gives_no_figure(world):
    d = weekdays(301)  # neither a price nor the exchange rate of its cost
    pid = world["portfolio"](("AAA", 9000, "EUR", hist(d, FALLS), True), ("ZZZ", 1, "XYZ", hist(d, FALLS), False))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["available"] is False and "ZZZ (unknown value)" in r["reason"]


async def test_missing_exchange_rate_is_said(world):
    d = weekdays(301)
    pid = world["portfolio"](("AAA", 1000, "EUR", hist(d, FALLS), True), ("USA", 1000, "USD", hist(d, FALLS, currency="USD"), True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["available"] is False and "USA" in r["reason"]


async def test_history_that_stopped_is_not_used(world):
    old = weekdays(301, end=TODAY - 60)
    r = (await svc.value_at_risk(world["portfolio"](("OLD", 1000, "EUR", hist(old, FALLS), True))))["data"]
    assert r["available"] is False and "history stops on 2026-10-2" in r["reason"]


async def test_too_few_common_sessions_gives_no_figure(world):
    a, b = weekdays(400)[::2], weekdays(301)
    a = sorted(set(a) | set(b[:120]))
    pid = world["portfolio"](("AAA", 1000, "EUR", hist(a, [0.01] * (len(a) - 1)), True), ("BBB", 1000, "EUR", hist(b, FALLS), True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["available"] is False and "common to all positions" in r["reason"] and "250" in r["reason"]


async def test_weekend_of_a_crypto_counts_in_the_next_common_session(world):
    d = weekdays(301)
    every = list(range(d[0], TODAY))
    btc = hist(every, [-0.01] * (len(every) - 1))
    pid = world["portfolio"](("BTC", 1000, "EUR", btc, True), ("AAA", 1000, "EUR", hist(d, [0] * 300), True))
    r = (await svc.value_at_risk(pid))["data"]
    assert r["returns"] == 300
    # 50 % of a crypto losing 1 % a day: three days on Mondays (0.99^3 - 1 = -2.9701 %), about 1 session in 5
    assert r["levels"][0]["var_pct"] == pytest.approx(2.9701 / 2, abs=1e-4)


async def test_empty_portfolio(world):
    r = (await svc.value_at_risk(svc.create_portfolio("Empty")["id"]))["data"]
    assert r["available"] is False and r["reason"] == "No open position."


def test_api():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    assert client.get("/api/portfolios/999/var").status_code == 404
    pid = client.post("/api/portfolios", json={"name": "Trial"}).json()["id"]
    assert client.get(f"/api/portfolios/{pid}/var").json()["data"]["reason"] == "No open position."
