"""Banks and insurers have no DCF (debt is their raw material). The precise activity decides, not the whole sector."""
import pytest

from app.core.http import UpstreamError
from app.providers import sec, yahoo
from app.services import equity


@pytest.mark.parametrize("industry", [
    "Banks - Diversified", "Banks - Regional", "Insurance - Life", "Insurance - Property & Casualty",
    "Insurance - Diversified", "Insurance - Reinsurance", "Insurance - Specialty"])
def test_banks_and_insurers_have_no_dcf(industry):
    assert equity.dcf_unsuited(industry) == industry


@pytest.mark.parametrize("industry", [
    "Credit Services",  # Visa
    "Asset Management",  # BlackRock
    "Capital Markets", "Financial Data & Stock Exchanges", "Insurance Brokers", "Healthcare Plans",
    "Consumer Electronics", None])
def test_other_companies_keep_their_dcf(industry):
    assert equity.dcf_unsuited(industry) is None


@pytest.mark.parametrize(("industry", "expected"), [("Banks - Diversified", "Banks - Diversified"), ("Credit Services", None)])
async def test_company_page_says_it(monkeypatch, industry, expected):
    async def summary(*_):
        return {"price": {"regularMarketPrice": 300.0, "currency": "USD"}, "financialData": {"financialCurrency": "USD"},
                "assetProfile": {"sector": "Financial Services", "industry": industry}}

    async def fundamentals(symbol, freq):
        return {"symbol": symbol, "currency": "USD", "periods": [], "statements": {"income": {}, "balance": {}, "cashflow": {}}}

    monkeypatch.setattr(yahoo, "quote_summary", summary)
    monkeypatch.setattr(yahoo, "fundamentals", fundamentals)
    assert (await equity.profile("X"))["data"]["dcf_unsuited"] == expected


@pytest.mark.parametrize(("sic", "expected"), [
    ("6021", "SEC activity"),  # JPMorgan: national commercial banks
    ("6331", "SEC activity"),  # AIG: fire, marine & casualty insurance
    ("7389", None),  # Visa
    ("6211", None),  # BlackRock
    ("6411", None),  # insurance brokers
    ("6324", None),  # health plans
    ("", None), (None, None)])
async def test_sec_activity_code_is_used_when_yahoo_refuses_the_profile(monkeypatch, sic, expected):
    async def refuse(*_):
        raise UpstreamError("yahoo", "HTTP 429", 429)

    async def fundamentals(symbol, freq):
        return {"symbol": symbol, "currency": "USD", "periods": ["2025-12-31"],
                "statements": {"income": {"NetIncome": {"2025-12-31": 5}}, "balance": {}, "cashflow": {}}}

    async def tickers():
        return {"X": {"cik": 1, "name": "X", "ticker": "X"}}

    async def submissions(_):
        return {"sic": sic, "sic_description": "SEC activity", "filings": []}

    for name in ("quote_summary", "quotes", "chart"):
        monkeypatch.setattr(yahoo, name, refuse)
    monkeypatch.setattr(yahoo, "fundamentals", fundamentals)
    monkeypatch.setattr(sec, "ticker_map", tickers)
    monkeypatch.setattr(sec, "submissions", submissions)
    assert (await equity.profile("X"))["data"]["dcf_unsuited"] == expected
