"""Company page: exchange rate between the statements and the price, so that both can be compared."""
import pytest

from app.providers import yahoo
from app.services import equity
from tests.test_quote_fallback import chart, company, refused, statements, ts  # noqa: F401 (fixtures)


async def test_rate_from_statement_currency_to_price_currency(refused, company):  # noqa: F811
    """TotalEnergies: statements in USD, price in EUR."""
    refused["TTE.PA"] = chart("TTE.PA", price=100.0, cur="EUR")
    refused["EURUSD=X"] = chart("EURUSD=X", price=1.25, typ="CURRENCY")
    company["TTE.PA", "annual"] = statements("USD")
    fx = (await equity.profile("TTE.PA"))["data"]["fx"]
    assert (fx["from"], fx["price_currency"], fx["quote_currency"]) == ("USD", "EUR", "EUR")
    assert fx["rate"] == 1.25 and fx["pair"] == "EURUSD=X"  # 1 EUR = 1.25 USD
    assert fx["per_share"] == pytest.approx(0.8)  # 1 USD = 0.80 EUR
    assert fx["as_of"] == ts("2026-12-21", 21)


@pytest.mark.parametrize(("symbol", "minor", "major"), [("SHEL.L", "GBp", "GBP"), ("BHG.JO", "ZAc", "ZAR")])
async def test_prices_in_pence_and_cents(refused, company, symbol, minor, major):  # noqa: F811
    refused[symbol] = chart(symbol, price=2500.0, cur=minor)
    refused[f"{major}USD=X"] = chart(f"{major}USD=X", price=1.25, typ="CURRENCY")
    company[symbol, "annual"] = statements("USD")
    fx = (await equity.profile(symbol))["data"]["fx"]
    assert (fx["price_currency"], fx["quote_currency"], fx["rate"]) == (minor, major, 1.25)
    assert fx["per_share"] == pytest.approx(80)  # 1 USD = 0.80 GBP = 80 pence


async def test_pence_price_with_statements_in_pounds_needs_no_rate(refused, company):  # noqa: F811
    refused["TSCO.L"] = chart("TSCO.L", price=500.0, cur="GBp")
    company["TSCO.L", "annual"] = statements("GBP")
    fx = (await equity.profile("TSCO.L"))["data"]["fx"]
    assert (fx["rate"], fx["pair"], fx["as_of"]) == (1, None, None) and fx["per_share"] == pytest.approx(100)


async def test_same_currency_is_not_converted(refused, company):  # noqa: F811
    refused["AAPL"] = chart(price=100.0)
    company["AAPL", "annual"] = statements("USD")
    fx = (await equity.profile("AAPL"))["data"]["fx"]
    assert (fx["rate"], fx["per_share"], fx["pair"]) == (1, 1, None)


async def test_unavailable_rate_is_said_not_guessed(refused, company):  # noqa: F811
    refused["TTE.PA"] = chart("TTE.PA", price=100.0, cur="EUR")
    company["TTE.PA", "annual"] = statements("USD")
    fx = (await equity.profile("TTE.PA"))["data"]["fx"]
    assert fx["rate"] is None and fx["per_share"] is None and fx["pair"] == "EURUSD=X"


async def test_full_company_page_carries_the_rate_too(refused, company, monkeypatch):  # noqa: F811
    async def summary(*_):
        return {"price": {"regularMarketPrice": 2500.0, "currency": "GBp", "marketCap": 1000.0},
                "financialData": {"financialCurrency": "USD"}}

    monkeypatch.setattr(yahoo, "quote_summary", summary)
    refused["GBPUSD=X"] = chart("GBPUSD=X", price=1.25, typ="CURRENCY")
    company["SHEL.L", "annual"] = statements("USD")
    d = (await equity.profile("SHEL.L"))["data"]
    assert "partial" not in d
    assert d["fx"]["rate"] == 1.25 and d["fx"]["per_share"] == pytest.approx(80)
