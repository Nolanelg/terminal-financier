from datetime import date, datetime, timedelta, timezone

import pytest

from app.analytics import perf
from app.analytics import portfolio as pa
from app.services import portfolio as svc


def tx(date, typ, sym="AAA", q=0, p=0, fee=0, cur="EUR"):
    return {"date": date, "type": typ, "symbol": sym, "quantity": q, "price": p, "fees": fee, "currency": cur}


def test_average_cost_and_realized_pnl():
    pos, cash, warn = pa.build_positions([
        tx("2024-01-01", "BUY", q=10, p=100, fee=10),  # cost 1010
        tx("2024-02-01", "BUY", q=10, p=120),  # cost 2210, avg 110.5
        tx("2024-03-01", "SELL", q=5, p=130, fee=5),  # realized 5*(130-110.5)-5 = 92.5
        tx("2024-04-01", "DIVIDEND", p=12),
    ])
    p = pos["AAA"]
    assert p.quantity == 15
    assert p.avg_cost == pytest.approx(110.5)
    assert p.realized == pytest.approx(92.5)
    assert p.dividends == 12
    assert cash["EUR"] == pytest.approx(-1010 - 1200 + 650 - 5 + 12)
    assert warn == []


def test_oversell_is_capped_with_warning():
    pos, _, warn = pa.build_positions([tx("2024-01-01", "BUY", q=1, p=10), tx("2024-01-02", "SELL", q=5, p=10)])
    assert pos["AAA"].quantity == 0
    assert warn and "exceeds" in warn[0]


def test_twr_neutralises_flows_even_on_weekends():
    days = ["2024-01-05", "2024-01-08", "2024-01-09"]  # Fri, Mon, Tue
    prices = {"AAA": {"2024-01-05": 10, "2024-01-08": 10, "2024-01-09": 11}}
    txs = [tx("2024-01-05", "BUY", q=10, p=10), tx("2024-01-06", "BUY", q=10, p=10)]  # 2nd buy on Saturday
    res = pa.twr_series(days, prices, txs, lambda c, d: 1.0)
    # Monday: value doubles because of the Saturday purchase -> must be a 0% return, not +100%
    assert res["returns"][0] == pytest.approx(0.0)
    assert res["returns"][1] == pytest.approx(0.1)
    assert res["index"][-1] == pytest.approx(110)


def test_twr_includes_dividends():
    days = ["2024-01-01", "2024-01-02"]
    prices = {"AAA": {"2024-01-01": 10, "2024-01-02": 10}}
    txs = [tx("2024-01-01", "BUY", q=10, p=10), tx("2024-01-02", "DIVIDEND", p=5)]
    res = pa.twr_series(days, prices, txs, lambda c, d: 1.0)
    assert res["returns"][0] == pytest.approx(0.05)


def test_csv_parse_ok_and_errors():
    rows, errs = pa.parse_csv("date;symbol;type;quantity;price;fees;currency\n"
                              "2024-01-02;aapl;buy;10;190,5;1;usd\n2024-02-01;;DEPOSIT;;1000;;EUR\n")
    assert errs == []
    assert rows[0]["symbol"] == "AAPL" and rows[0]["price"] == 190.5 and rows[0]["type"] == "BUY"
    assert rows[1]["type"] == "DEPOSIT"
    rows, errs = pa.parse_csv("date,symbol,type,quantity,price\n2024-13-01,X,BUY,1,1\n2024-01-01,X,HOLD,1,1\n"
                              "2024-01-01,,BUY,1,1\n")
    assert len(errs) == 3 and rows == []
    _, errs = pa.parse_csv("foo,bar\n1,2\n")
    assert "missing column" in errs[0]


# ------------------------------------------------------------------ service level (network calls replaced)
def _ts(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def _portfolio(monkeypatch, txs, prices, fx=None, types=None, benchmark="BENCH"):
    """Create a EUR portfolio whose market data come from ``prices`` / ``fx`` ({symbol: {day: value}})."""
    data = {**prices, **{f"{cur}EUR=X": s for cur, s in (fx or {}).items()}}
    types = types or {}

    async def quotes(symbols):
        return {s: {"symbol": s, "currency": next(t["currency"] for t in txs if t["symbol"] == s),
                    "price": prices[s][max(prices[s])], "type": types.get(s, "EQUITY")} for s in symbols}, {}

    async def history(symbol, range_="2y", interval="1d"):
        if symbol not in data:
            raise RuntimeError("no data")
        cur = next((t["currency"] for t in txs if t["symbol"] == symbol), "EUR")
        bars = [{"t": _ts(d), "c": c} for d, c in sorted(data[symbol].items())]
        return {"currency": cur, "instrument_type": types.get(symbol, "EQUITY"), "price": bars[-1]["c"],
                "bars": bars}, {}

    async def profiles(symbols):
        return {}

    monkeypatch.setattr(svc, "get_quotes", quotes)
    monkeypatch.setattr(svc, "get_history", history)
    monkeypatch.setattr(svc, "_profiles", profiles)
    pid = svc.create_portfolio("T", "EUR", benchmark)["id"]
    svc.add_transactions(pid, txs)
    return pid


async def test_cost_base_ignores_shares_already_sold(monkeypatch):
    pid = _portfolio(monkeypatch, [tx("2024-01-02", "BUY", q=10, p=100), tx("2024-02-01", "SELL", q=10, p=150),
                                   tx("2024-03-01", "BUY", q=10, p=200)], {"AAA": {"2024-03-04": 200}})
    r = (await svc.valuation(pid))["data"]
    assert r["positions"][0]["cost_base"] == pytest.approx(2000)
    assert r["summary"]["unrealized"] == pytest.approx(0)
    assert r["summary"]["realized"] == pytest.approx(500)
    assert r["summary"]["total_pnl"] == pytest.approx(500)


async def test_cost_base_uses_fx_of_each_buy_and_shrinks_pro_rata(monkeypatch):
    fx = {"USD": {"2024-01-02": 0.90, "2024-02-01": 0.80, "2024-03-01": 0.95, "2024-04-01": 1.0}}
    txs = [tx("2024-01-02", "BUY", q=10, p=100, fee=10, cur="USD"),  # 1010 USD x 0.90 = 909 EUR
           tx("2024-02-01", "SELL", q=5, p=150, cur="USD"),  # half is left: 454.5 EUR
           tx("2024-03-01", "BUY", q=5, p=200, cur="USD"),  # + 1000 USD x 0.95 = 1404.5 EUR
           tx("2024-04-01", "SELL", q=4, p=210, cur="USD")]  # 6 shares left out of 10
    pid = _portfolio(monkeypatch, txs, {"AAA": {"2024-04-01": 210}}, fx)
    r = (await svc.valuation(pid))["data"]
    assert r["positions"][0]["cost_base"] == pytest.approx(1404.5 * 6 / 10)
    assert r["positions"][0]["unrealized_base"] == pytest.approx(6 * 210 * 1.0 - 1404.5 * 6 / 10)


def test_twr_index_keeps_its_level_while_the_portfolio_is_empty():
    days = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-08"]
    prices = {"AAA": dict(zip(days, [10, 15, 15, 15, 20, 22]))}
    txs = [tx("2024-01-01", "BUY", q=10, p=10), tx("2024-01-03", "SELL", q=10, p=15),
           tx("2024-01-05", "BUY", q=10, p=20)]
    res = pa.twr_series(days, prices, txs, lambda c, d: 1.0)
    assert res["index"] == pytest.approx([100, 150, 150, 150, 150, 165])
    assert perf.max_drawdown(res["index"])["max_drawdown"] == 0


def _calendar(n: int, end: date = date(2024, 12, 31)) -> list[str]:
    return [(end - timedelta(days=n - 1 - i)).isoformat() for i in range(n)]


def _walk(days, seed, weekdays_only=False):
    """Deterministic pseudo-random price path."""
    out, px, x = {}, 100.0, seed
    for d in days:
        if weekdays_only and date.fromisoformat(d).weekday() >= 5:
            continue
        x = (x * 1103515245 + 12345) % 2**31
        px *= 1 + (x / 2**31 - 0.5) * 0.04
        out[d] = px
    return out


def _week(days):
    return [d for d in days if date.fromisoformat(d).weekday() < 5]


async def test_risk_of_mixed_portfolio_uses_weekdays_only(monkeypatch):
    days = _calendar(800)
    stock, coin, bench = _walk(days, 1, True), _walk(days, 2), _walk(days, 3, True)
    start = _week(days)[0]
    txs = [tx(start, "BUY", "AAA", q=10, p=stock[start]), tx(start, "BUY", "BTC-EUR", q=10, p=coin[start])]
    pid = _portfolio(monkeypatch, txs, {"AAA": stock, "BTC-EUR": coin, "BENCH": bench},
                     types={"BTC-EUR": "CRYPTOCURRENCY"})
    r = await svc.analytics(pid)
    # expected values rebuilt independently: portfolio value on the last 253 weekdays
    wk = _week(days)[-253:]
    value = [10 * stock[d] + 10 * coin[d] for d in wk]
    risk = r["data"]["risk"]
    assert risk["volatility"] == pytest.approx(perf.annualized_vol(value, 252))
    assert risk["sharpe_rf0"] == pytest.approx(perf.sharpe(value))
    assert risk["beta"] == pytest.approx(perf.beta(value, [bench[d] for d in wk]))
    assert "weekdays" in r["provenance"]["note"] and "252" in r["provenance"]["note"]


async def test_risk_of_crypto_only_portfolio_uses_365_days(monkeypatch):
    days = _calendar(800)
    coin, bench = _walk(days, 2), _walk(days, 3)
    pid = _portfolio(monkeypatch, [tx(days[0], "BUY", "BTC-EUR", q=1, p=coin[days[0]])],
                     {"BTC-EUR": coin, "BENCH": bench}, types={"BTC-EUR": "CRYPTOCURRENCY"})
    r = await svc.analytics(pid)
    value = [coin[d] for d in days[-366:]]
    risk = r["data"]["risk"]
    assert risk["volatility"] == pytest.approx(perf.annualized_vol(value, 365))
    assert risk["sharpe_rf0"] == pytest.approx(perf.sharpe(value) * (365 / 252) ** 0.5)
    assert risk["beta"] == pytest.approx(perf.beta(value, [bench[d] for d in days[-366:]]))
    assert "365" in r["provenance"]["note"]


async def test_risk_of_stock_portfolio_is_unchanged(monkeypatch):
    days = _calendar(800)
    stock, bench = _walk(days, 1, True), _walk(days, 3, True)
    start = _week(days)[0]
    pid = _portfolio(monkeypatch, [tx(start, "BUY", q=1, p=stock[start])], {"AAA": stock, "BENCH": bench})
    risk = (await svc.analytics(pid))["data"]["risk"]
    assert risk["volatility"] == pytest.approx(perf.annualized_vol([stock[d] for d in _week(days)[-253:]]))


async def test_stock_sold_over_a_year_ago_does_not_count_as_non_crypto(monkeypatch):
    days = _calendar(800)
    wk = _week(days)
    stock, coin = _walk(days, 1, True), _walk(days, 2)
    txs = [tx(wk[0], "BUY", "AAA", q=1, p=stock[wk[0]]), tx(wk[50], "SELL", "AAA", q=1, p=stock[wk[50]]),
           tx(wk[20], "BUY", "BTC-EUR", q=1, p=coin[wk[20]])]
    pid = _portfolio(monkeypatch, txs, {"AAA": stock, "BTC-EUR": coin}, types={"BTC-EUR": "CRYPTOCURRENCY"})
    risk = (await svc.analytics(pid))["data"]["risk"]
    assert risk["volatility"] == pytest.approx(perf.annualized_vol([coin[d] for d in days[-366:]], 365))
