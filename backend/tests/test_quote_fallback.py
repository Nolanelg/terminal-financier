"""When Yahoo refuses live quotes, prices are rebuilt from its price history (one chart per symbol)."""
from datetime import datetime, timezone

import pytest

from app.core.context import get_cache
from app.core.http import UpstreamError
from app.providers import yahoo
from app.services import alerts, equity, market
from app.services import portfolio as svc


def ts(day: str, hour: int = 14, minute: int = 30) -> int:
    return int(datetime.fromisoformat(f"{day}T{hour:02}:{minute:02}:00").replace(tzinfo=timezone.utc).timestamp())


def chart(symbol="AAPL", closes=None, price=342.01, at=ts("2026-12-21", 21), offset=-5 * 3600, cur="USD",
          typ="EQUITY", hour=14):
    closes = closes or {"2026-12-17": 328.73, "2026-12-18": 337.76, "2026-12-21": 342.01}
    return {"symbol": symbol, "name": f"{symbol} Inc.", "currency": cur, "exchange": "NasdaqGS", "timezone": "?/Not_Installed", "utc_offset": offset,
            "instrument_type": typ, "price": price, "market_time": at,
            "previous_close": 300.0,  # Yahoo's chartPreviousClose: the close before the requested RANGE, not yesterday
            "day_high": 343.0, "day_low": 336.0, "fifty_two_week_high": 360.83, "fifty_two_week_low": 243.42,
            "bars": [{"t": ts(d, hour, 0 if hour != 14 else 30), "o": c, "h": c, "l": c, "c": c, "v": 1, "a": c}
                     for d, c in closes.items()], "dividends": []}


@pytest.fixture
def refused(monkeypatch):
    """Yahoo refuses quotes and company profiles; ``charts`` holds what its price history answers."""
    charts: dict[str, dict] = {}

    async def refuse(*_):
        raise UpstreamError("yahoo", "HTTP 429 for query1.finance.yahoo.com", 429)

    async def one_chart(symbol, *_):
        if symbol not in charts:
            raise UpstreamError("yahoo", f"no chart for {symbol}")
        return charts[symbol]

    monkeypatch.setattr(yahoo, "quotes", refuse)
    monkeypatch.setattr(yahoo, "quote_summary", refuse)
    monkeypatch.setattr(yahoo, "chart", one_chart)
    return charts


async def test_quote_is_built_from_price_history(refused):
    refused["AAPL"] = chart()
    q = (await market.get_quotes(["AAPL"]))[0]["AAPL"]
    assert (q["price"], q["currency"], q["name"], q["type"]) == (342.01, "USD", "AAPL Inc.", "EQUITY")
    assert q["market_time"] == ts("2026-12-21", 21)
    assert (q["high_52w"], q["low_52w"]) == (360.83, 243.42)
    assert q["price_source"] == "history"
    assert q["delay_minutes"] is None and q["realtime"] is False


async def test_day_change_uses_previous_session_not_start_of_range(refused):
    refused["AAPL"] = chart()
    q = (await market.get_quotes(["AAPL"]))[0]["AAPL"]
    assert q["previous_close"] == 337.76
    assert q["change"] == pytest.approx(4.25)
    assert q["change_pct"] == pytest.approx(1.2583, abs=1e-4)


async def test_day_change_when_todays_bar_is_not_there_yet(refused):
    """Price of the 22nd, last daily bar of the 21st: the previous session IS that last bar."""
    refused["AAPL"] = chart(price=350.0, at=ts("2026-12-22", 15))
    q = (await market.get_quotes(["AAPL"]))[0]["AAPL"]
    assert q["previous_close"] == 342.01


async def test_sessions_are_dated_in_the_exchange_time_zone(refused):
    """Sydney opens at 23:00 UTC the day before: the bar and the price belong to the same local day."""
    refused["BHP.AX"] = chart("BHP.AX", {"2026-12-17": 40.0, "2026-12-20": 41.0, "2026-12-21": 42.0}, 42.0,
                              ts("2026-12-22", 5), 11 * 3600, "AUD", hour=23)
    assert (await market.get_quotes(["BHP.AX"]))[0]["BHP.AX"]["previous_close"] == 41.0


def test_chart_exposes_the_exchange_utc_offset():
    """Windows has no time zone database: the offset sent with the price is used instead."""
    assert yahoo.parse_chart({"meta": {"gmtoffset": -18000}})["utc_offset"] == -18000


async def test_last_close_is_used_without_market_price(refused):
    refused["AAPL"] = chart(price=None, at=None)
    q = (await market.get_quotes(["AAPL"]))[0]["AAPL"]
    assert q["price"] == 342.01 and q["previous_close"] == 337.76
    assert q["market_time"] == ts("2026-12-21")


async def test_one_failing_symbol_does_not_hide_the_others(refused):
    refused["AAPL"] = chart()
    env = await market.quotes_env(["AAPL", "NOPE"])
    assert [r["price"] for r in env["data"]] == [342.01, None]
    assert env["provenance"]["status"] == "partial"


async def test_refusal_is_raised_when_no_history_answers(refused):
    with pytest.raises(UpstreamError, match="429"):
        await market.get_quotes(["NOPE"])


async def test_history_replaces_an_old_saved_quote(refused):
    """The cache would otherwise serve the last good quote, however old it is."""
    get_cache().put("yq:AAPL,OLD", [{"symbol": "AAPL", "price": 100.0}, {"symbol": "OLD", "price": 7.0}])
    get_cache()._mem["yq:AAPL,OLD"] = (get_cache()._mem["yq:AAPL,OLD"][0], 0)
    refused["AAPL"] = chart()
    q, meta = await market.get_quotes(["AAPL", "OLD"])
    assert q["AAPL"]["price"] == 342.01
    assert q["OLD"]["price"] == 7.0 and meta["stale"]


async def test_origin_is_shown_and_no_delay_is_invented(refused):
    refused["AAPL"] = chart()
    p = (await market.quotes_env(["AAPL"]))["provenance"]
    assert p["timeliness"] == "unspecified" and p["delay_minutes"] is None
    assert p["source"] == "Yahoo price history" and "refused" in p["note"]


async def test_heatmap_uses_price_history(refused, monkeypatch):
    monkeypatch.setattr(market.ins, "CAC40", ["AAPL"])
    refused["AAPL"] = chart()
    env = await market.heatmap("cac40")
    assert env["data"][0]["price"] == 342.01 and env["data"][0]["change_pct"] == pytest.approx(1.2583, abs=1e-4)
    assert "price history" in env["provenance"]["source"]


async def test_portfolio_is_valued_from_price_history(refused):
    pid = svc.create_portfolio("T", "USD")["id"]
    svc.add_transactions(pid, [dict(date="2026-01-05", symbol="AAPL", type="BUY", quantity=10, price=300, fees=0,
                                    currency="USD")])
    refused["AAPL"] = chart()
    env = await svc.valuation(pid)
    assert env["data"]["summary"]["market_value"] == pytest.approx(3420.1)
    assert env["data"]["summary"]["day_pnl"] == pytest.approx(42.5)
    assert env["data"]["positions"][0]["price_source"] == "history"
    assert env["provenance"]["source"] == "Your transactions + Yahoo price history & FX"
    assert "refused" in env["provenance"]["note"]


async def test_alerts_use_price_history_and_say_so(refused):
    refused["AAPL"] = chart()
    alerts.create_alert("price_above", "AAPL", {"level": 340}, None, False)
    assert await alerts.evaluate_all() == 1
    assert "price history" in alerts.events()[0]["message"]


# ------------------------------------------------------------------------------- company page
def statements(cur="USD", **income):
    p = "2026-09-30"
    inc = {"TotalRevenue": 1000.0, "NetIncome": 200.0, "EBIT": 300.0, "NormalizedEBITDA": 400.0, **income}
    bal = {"StockholdersEquity": 500.0, "TotalEquityGrossMinorityInterest": 520.0, "TotalDebt": 150.0,
           "CashCashEquivalentsAndShortTermInvestments": 50.0, "OrdinarySharesNumber": 10.0}
    return {"symbol": "X", "currency": cur, "periods": [p], "line_sources": {}, "statements": {
        "income": {k: {p: v} for k, v in inc.items()}, "balance": {k: {p: v} for k, v in bal.items()},
        "cashflow": {"FreeCashFlow": {p: 100.0}}}}


@pytest.fixture
def company(refused, monkeypatch):
    funds: dict[str, dict] = {}

    async def fundamentals(symbol, freq):
        if (symbol, freq) not in funds:
            raise UpstreamError("yahoo", "no statements")
        return funds[symbol, freq]

    async def no_sec(_):
        return None

    monkeypatch.setattr(yahoo, "fundamentals", fundamentals)
    monkeypatch.setattr(equity, "_cik_for", no_sec)
    return funds


async def test_partial_company_page_when_profile_is_refused(refused, company):
    refused["AAPL"] = chart(price=100.0)
    company["AAPL", "annual"] = statements()
    env = await equity.profile("AAPL")
    d = env["data"]
    assert (d["price"], d["name"], d["currency"]) == (100.0, "AAPL Inc.", "USD")
    assert (d["stats"]["high_52w"], d["stats"]["low_52w"]) == (360.83, 243.42)
    assert d["stats"]["shares_outstanding"] == 10 and d["stats"]["market_cap"] == 1000
    assert d["stats"]["enterprise_value"] == 1120  # + net debt 100 + minorities 20
    v = d["valuation"]
    assert v["basis"] == "2026-09-30" and v["pe_fy"] == 5 and v["pe_ttm"] is None
    assert v["price_to_book"] == 2 and v["price_to_sales"] == 1 and v["ev_to_ebitda"] == 2.8
    assert v["fcf_yield"] == 10
    assert env["provenance"]["status"] == "partial" and d["partial"] is True
    assert {"analyst opinions", "shareholders", "business description"} <= set(d["unavailable"])
    assert d["description"] is None and d["stats"]["beta"] is None


async def test_partial_page_converts_statement_currency(refused, company):
    """TotalEnergies: quoted in EUR, statements in USD."""
    refused["TTE.PA"] = chart("TTE.PA", price=100.0, cur="EUR")
    refused["EURUSD=X"] = chart("EURUSD=X", price=1.25, typ="CURRENCY")
    company["TTE.PA", "annual"] = statements()
    d = (await equity.profile("TTE.PA"))["data"]
    assert d["stats"]["market_cap"] == 1000  # EUR
    assert d["valuation"]["pe_fy"] == 6.25  # 1000 EUR = 1250 USD / 200 USD
    assert d["stats"]["enterprise_value"] == pytest.approx((1250 + 120) / 1.25)


async def test_partial_page_without_exchange_rate_gives_no_ratio(refused, company):
    refused["TTE.PA"] = chart("TTE.PA", price=100.0, cur="EUR")
    company["TTE.PA", "annual"] = statements()
    d = (await equity.profile("TTE.PA"))["data"]
    assert d["valuation"]["pe_fy"] is None and d["stats"]["enterprise_value"] is None


async def test_partial_page_london_prices_are_in_pence(refused, company):
    refused["SHEL.L"] = chart("SHEL.L", price=2500.0, cur="GBp")
    company["SHEL.L", "annual"] = statements("GBP")
    assert (await equity.profile("SHEL.L"))["data"]["stats"]["market_cap"] == 250


async def test_partial_page_uses_the_latest_share_count(refused, company):
    refused["MC.PA"] = chart("MC.PA", price=100.0, cur="EUR")
    company["MC.PA", "annual"] = statements("EUR")
    company["MC.PA", "quarterly"] = {"periods": ["2026-12-01"], "currency": "EUR", "statements": {
        "income": {}, "cashflow": {}, "balance": {"OrdinarySharesNumber": {"2026-12-01": 9.0}}}}
    d = (await equity.profile("MC.PA"))["data"]
    assert d["stats"]["shares_outstanding"] == 9 and d["stats"]["shares_date"] == "2026-12-01"


async def test_partial_page_does_not_guess_the_share_count_of_an_adr(refused, company):
    """Alibaba in New York: 1 ADR = 8 ordinary shares, so price x ordinary shares would be 8 times too high."""
    refused["BABA"] = chart("BABA", price=100.0)
    company["BABA", "annual"] = statements("CNY")
    d = (await equity.profile("BABA"))["data"]
    assert d["stats"]["shares_outstanding"] is None and d["stats"]["market_cap"] is None
    assert "ADR" in d["stats"]["shares_note"]


async def test_partial_page_without_statements_keeps_the_price(refused, company):
    refused["BTC-USD"] = chart("BTC-USD", price=45000.0, typ="CRYPTOCURRENCY", offset=0)
    d = (await equity.profile("BTC-USD"))["data"]
    assert d["price"] == 45000.0 and d["type"] == "CRYPTOCURRENCY" and d["stats"]["market_cap"] is None


async def test_company_page_fails_when_nothing_answers(refused, company):
    with pytest.raises(UpstreamError):
        await equity.profile("NOPE")


async def test_symbol_left_out_of_a_good_answer_comes_from_history(monkeypatch):
    async def quotes(symbols):
        return [{"symbol": "USDEUR=X", "price": 0.93}]

    async def history(symbol):
        if symbol == "NOPE":
            raise UpstreamError("yahoo", "unknown symbol")
        return {"symbol": symbol, "price": 0.78, "price_source": "history"}, {}

    monkeypatch.setattr(market.yahoo, "quotes", quotes)
    monkeypatch.setattr(market, "_quote_from_history", history)
    q, meta = await market.get_quotes(["USDEUR=X", "USDGBP=X", "NOPE"])
    assert {s: r["price"] for s, r in q.items()} == {"USDEUR=X": 0.93, "USDGBP=X": 0.78}
    assert not meta["stale"]
