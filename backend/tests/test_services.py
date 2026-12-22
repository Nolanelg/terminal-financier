import asyncio

import pytest

from app.core.cache import Cache
from app.services import alerts, centralbanks, equity
from app.services import news as newsvc


def test_compute_ratios():
    fund = {"periods": ["2024-12-31", "2025-12-31"], "statements": {
        "income": {"TotalRevenue": {"2024-12-31": 100, "2025-12-31": 120}, "EBIT": {"2025-12-31": 30},
                   "NetIncome": {"2024-12-31": 10, "2025-12-31": 15}, "PretaxIncome": {"2025-12-31": 25},
                   "TaxProvision": {"2025-12-31": 5}, "EBITDA": {"2025-12-31": 40}},
        "balance": {"StockholdersEquity": {"2025-12-31": 100}, "TotalDebt": {"2025-12-31": 50},
                    "CashCashEquivalentsAndShortTermInvestments": {"2025-12-31": 10}},
        "cashflow": {"OperatingCashFlow": {"2025-12-31": 35}, "CapitalExpenditure": {"2025-12-31": -5}}}}
    r = equity.compute_ratios(fund)["2025-12-31"]
    assert r["revenue_growth"] == pytest.approx(20)
    assert r["net_income_growth"] == pytest.approx(50)
    assert r["operating_margin"] == pytest.approx(25)
    assert r["effective_tax_rate"] == pytest.approx(20)
    assert r["roic"] == pytest.approx(30 * 0.8 / 150 * 100)  # invested capital = equity + debt
    assert r["fcf"] == 30
    assert r["net_debt"] == 40 and r["net_debt_to_ebitda"] == pytest.approx(1.0)
    assert r["roe"] == pytest.approx(15)


def test_screen_query_builder():
    q = equity.build_screen_query({"regions": ["FR", "xx"], "sectors": ["Energy"],
                                   "ranges": {"pe": {"max": 15}, "roe": {"min": 10, "max": 40}, "bogus": {"min": 1}}})
    ops = q["operands"]
    assert ops[0]["operands"] == [{"operator": "eq", "operands": ["region", "fr"]}]
    assert {"operator": "lt", "operands": ["peratio.lasttwelvemonths", 15.0]} in ops
    assert {"operator": "btwn", "operands": ["returnonequity.lasttwelvemonths", 10.0, 40.0]} in ops
    assert len(ops) == 4
    assert equity.build_screen_query({})["operands"][0]["operator"] == "gt"  # default large-cap guard


def test_rate_changes_and_compression():
    pts = [{"date": f"2024-01-0{i}", "value": v} for i, v in enumerate([5, 5, 5.25, 5.25, 5], start=1)]
    ch = centralbanks.rate_changes(pts)
    assert [c["change_bp"] for c in ch] == [25.0, -25.0]
    comp = centralbanks.compress_steps(pts)
    assert [p["date"] for p in comp] == ["2024-01-01", "2024-01-03", "2024-01-05"]


def test_news_tagging_and_dedupe():
    a = newsvc.tag({"title": "ECB cuts rates as euro-area inflation slows", "summary": "", "region": "EU",
                    "category": "markets", "url": "https://a.test/1?x=1", "source": "A", "published": 2})
    assert "central_banks" in a["assets"] and "rates" in a["assets"] and "macro" in a["assets"]
    assert "EU" in a["countries"]
    b = dict(a, url="https://b.test/other", source="B", published=1)
    c = dict(a, url="https://a.test/1", source="C", published=0)
    out = newsvc.dedupe([a, b, c])
    assert len(out) == 1 and set(out[0]["also"]) == {"B", "C"}
    assert newsvc.apply_filters(out, q="inflation", asset="rates") == out
    assert newsvc.apply_filters(out, country="JP") == []


def test_alert_condition_logic():
    assert alerts.evaluate_price("price_above", {"level": 100}, {"symbol": "X", "price": 101})[0]
    assert not alerts.evaluate_price("price_below", {"level": 100}, {"symbol": "X", "price": 101})[0]
    assert alerts.evaluate_price("change_below", {"pct": -2}, {"symbol": "X", "change_pct": -2.5})[0]
    assert alerts.evaluate_price("price_above", {"level": 1}, {"symbol": "X", "price": None})[0] is False


def test_alert_engine_fires_once_then_rearms(monkeypatch):
    from app.services import market

    price = {"v": 105.0}

    async def fake_quotes(symbols):
        return {s: {"symbol": s, "price": price["v"], "change_pct": 0.0} for s in symbols}, {}

    monkeypatch.setattr(market, "get_quotes", fake_quotes)
    alerts.create_alert("price_above", "XYZ", {"level": 100}, "t", repeat=True)
    assert asyncio.run(alerts.evaluate_all()) == 1
    assert asyncio.run(alerts.evaluate_all()) == 0  # still above: no spam
    price["v"] = 95.0
    asyncio.run(alerts.evaluate_all())  # re-arms
    price["v"] = 101.0
    assert asyncio.run(alerts.evaluate_all()) == 1
    assert len(alerts.events()) == 2


def test_alert_validation():
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        alerts.create_alert("nope", "X", {}, None, False)
    with pytest.raises(HTTPException):
        alerts.create_alert("price_above", "X", {}, None, False)
    with pytest.raises(HTTPException):
        alerts.create_alert("macro_release", None, {"series_id": "XX.unknown"}, None, False)


def test_cache_serves_stale_copy_when_upstream_fails():
    c = Cache(None)
    calls = {"n": 0}

    async def ok():
        calls["n"] += 1
        return {"v": 1}

    async def boom():
        raise RuntimeError("down")

    async def run():
        v, m = await c.get_or_fetch("k", 0, ok)
        assert v == {"v": 1} and not m.stale
        v, m = await c.get_or_fetch("k", 0, boom)
        assert v == {"v": 1} and m.stale and "down" in m.error
        with pytest.raises(RuntimeError):
            await c.get_or_fetch("other", 0, boom)
        # concurrent callers share one fetch
        c2 = Cache(None)

        async def slow():
            calls["n"] += 1
            await asyncio.sleep(0.05)
            return 1

        calls["n"] = 0
        await asyncio.gather(*(c2.get_or_fetch("s", 60, slow) for _ in range(5)))
        assert calls["n"] == 1

    asyncio.run(run())
