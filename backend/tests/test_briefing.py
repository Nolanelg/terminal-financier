from datetime import datetime, timedelta, timezone

import pytest

from app.analytics import briefing as b
from app.services import insights, market

NOW = datetime(2026, 12, 24, 9, 30, tzinfo=timezone.utc)
T = NOW.timestamp()


def row(region, change, age_h):
    return {"region": region, "change_pct": change, "market_time": T - age_h * 3600}


def test_breadth_separates_live_markets_from_last_close():
    out = b.breadth_by_region([row("EMEA", 1, 0.2), row("EMEA", -1, 16), row("Americas", 1, 11), row("EMEA", None, 0)],
                              NOW)
    emea, americas = out
    assert (emea["up"], emea["total"], emea["live"]) == (1, 2, 1)
    assert americas["live"] == 0 and americas["last_close"] == T - 11 * 3600


@pytest.mark.parametrize("up,total,tone", [(22, 23, "up"), (3, 23, "down"), (12, 23, "mixed")])
def test_headline_tone(up, total, tone):
    assert b.headline(up, total, 15.6)["tone"] == tone


def test_headline_without_data_or_vix():
    assert b.headline(0, 0, 15) is None
    assert "volatility" not in b.headline(5, 10, None)["detail"]
    assert "calm" in b.headline(5, 10, 15.6)["detail"] and "elevated" in b.headline(5, 10, 24)["detail"]


def ev(title, country="US", hours=2.0, **kw):
    return {"type": "economic", "title": title, "country": country,
            "time": (NOW + timedelta(hours=hours)).isoformat().replace("+00:00", "Z"), **kw}


def test_events_keep_what_matters_and_merge_the_same_release():
    out = b.pick_events([ev("CPI MM, SA"), ev("CPI YY, NSA"), ev("EIA Weekly Crude Runs"), ev("Non-Farm Payrolls"),
                         ev("CPI YY", "QA"), ev("GDP Deflator Final"), ev("Initial Jobless Clm", hours=-1)], NOW)
    assert [e["title"] for e in out] == ["CPI YY, NSA", "Non-Farm Payrolls"]


def test_events_next_24h_first_then_the_week_in_time_order():
    out = b.pick_events([ev("FOMC Decision Fed Funds Tgt Rate", hours=100), ev("Unemployment Rate", "JP", hours=5),
                         ev("CPI YY, NSA", hours=90), ev("GDP Final", hours=80)], NOW, n=3)
    assert [e["title"] for e in out] == ["Unemployment Rate", "CPI YY, NSA", "FOMC Decision Fed Funds Tgt Rate"]


def test_all_day_event_of_today_is_still_to_come():
    fomc = {"type": "central_bank", "title": "FOMC meeting", "country": "US", "time": "2026-12-24T00:00:00Z",
            "all_day": True}
    assert b.pick_events([fomc], NOW) == [fomc]
    assert b.pick_events([{**fomc, "time": "2026-12-23T00:00:00Z"}], NOW) == []


def item(title, assets, source="A", age_h=1, **kw):
    return {"title": title, "assets": assets, "source": source, "published": T - age_h * 3600, "category": "markets",
            **kw}


def test_news_drops_items_without_market_tag_and_limits_each_source():
    out = b.pick_news([item("Harry Potter series", []), item("Fed holds rates", ["rates", "central_banks"], age_h=3),
                       item("Stocks rise", ["equities"]), item("Oil slips", ["commodities"]),
                       item("Gold up", ["commodities"], source="B", age_h=5)], NOW)
    assert [i["source"] for i in out].count("A") == 2 and "Gold up" in [i["title"] for i in out]
    assert out[0]["title"] == "Fed holds rates"


def test_yield_statement_is_in_basis_points_and_vix_has_no_trend():
    y = {"symbol": "^TNX", "change_pct": 0.34, "change_bp": 1.7, "perf_bp": {"YTD": 86.5}}
    assert insights.statements_for("US 10Y", y, {})[0]["text"] == "US 10Y: +1.7 bp in the latest session, +86 bp YTD."
    vix = insights.statements_for("VIX", {"symbol": "^VIX", "change_pct": -1}, {"above_sma200": False, "rsi14": 20})
    assert [s["kind"] for s in vix] == ["fact"]


async def test_monitor_rows_of_yields_carry_basis_points(monkeypatch):
    async def quotes(symbols):
        return {s: {"symbol": s, "price": 5.0, "change": 0.02, "change_pct": 0.4} for s in symbols}, {}

    async def no_history(symbol):
        return None

    monkeypatch.setattr(market, "get_quotes", quotes)
    monkeypatch.setattr(market, "_hist_safe", no_history)
    rows, _, _ = await market.build_rows([("^TNX", {"unit": "%"}), ("GC=F", {"unit": "USD / troy oz"})])
    assert rows[0]["change_bp"] == pytest.approx(2) and "change_bp" not in rows[1]
