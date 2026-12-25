"""Live smoke tests against the real free APIs. Run with:  pytest -m live
They verify that each connector still returns well-formed, non-empty data (sources change)."""
import pytest

pytestmark = pytest.mark.live


async def test_live_yahoo_chart_quotes_search():
    from app.providers import yahoo

    h = (await yahoo.chart("^GSPC", "1mo", "1d"))
    assert len(h["bars"]) > 10 and h["currency"] == "USD"
    from app.services.market import get_quotes

    q, _ = await get_quotes(["AAPL", "MC.PA"])  # live quotes, or price history when Yahoo refuses them
    assert set(q) == {"AAPL", "MC.PA"} and all(x["price"] and x["change_pct"] is not None for x in q.values())
    s = (await yahoo.search("lvmh"))
    assert any(x["symbol"] == "MC.PA" for x in s["quotes"])


async def test_live_yahoo_fundamentals():
    from app.providers import yahoo

    f = (await yahoo.fundamentals("AAPL", "annual"))
    assert len(f["periods"]) >= 3 and "TotalRevenue" in f["statements"]["income"]


async def test_live_fred_ecb_eurostat_imf():
    from app.providers import stats

    assert (await stats.fred_series("UNRATE"))["points"][-1]["value"] > 0
    assert (await stats.ecb_series("FM", "D.U2.EUR.4F.KR.DFR.LEV", last_n=5))["points"]
    hicp = await stats.eurostat_series("prc_hicp_minr", {"geo": "FR", "unit": "RCH_A", "coicop18": "TOTAL"},
                                       since="2025-01")
    assert hicp["points"]
    assert "FRA" in (await stats.imf_indicator("NGDP_RPCH"))


async def test_live_treasury_boe_sec_coingecko():
    from app.providers import crypto, sec, stats

    assert (await stats.treasury_curve())[-1]["curve"]["10 Yr"] > 0
    assert (await stats.boe_series(["IUDBEDR"], "01/Oct/2026"))["IUDBEDR"]
    assert (await sec.ticker_map())["AAPL"]["cik"] == 320193
    assert (await crypto.cg_global())["dominance"]["btc"] > 10


async def test_live_cftc_positions():
    from app.services import cot

    env = await cot.report()
    rows = env["data"]["rows"]
    assert len(rows) == 14 and not env["data"]["missing"] and not env["errors"]
    assert all(r["net"] == r["long"] - r["short"] and r["oi"] > 0 and len(r["history"]) > 140 for r in rows)
    assert all(0 <= r["rank_3y"] <= 100 and r["change_1w"] is not None for r in rows)


async def test_live_central_bank_calendars_and_rss():
    from app.providers import cbsites, news

    assert (await cbsites.fomc_meetings())
    assert (await cbsites.ecb_meetings())
    assert (await news.fetch_feed(news.FEEDS_BY_ID["fed_press"]))
