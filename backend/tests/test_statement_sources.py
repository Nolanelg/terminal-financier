"""Yahoo still lists TotalRevenue and DilutedEPS but returns them empty (seen in December 2026)."""
import pytest

from app.core.http import UpstreamError
from app.providers import sec, yahoo
from app.services import equity

P1, P2 = "2025-09-30", "2026-09-30"


def series(key, *values, cur="USD"):
    t = f"annual{key}"
    pts = [{"asOfDate": d, "currencyCode": cur, "reportedValue": {"raw": v}} for d, v in zip((P1, P2), values)]
    return {"meta": {"type": [t]}, t: pts} if values else {"meta": {"type": [t]}}


def yahoo_returns(monkeypatch, *result):
    async def get_json(*_, **__):
        return {"timeseries": {"result": list(result)}}

    monkeypatch.setattr(yahoo, "_get_json", get_json)


def gaap(concept, unit, *values, form="10-K"):
    # US companies close on the last Saturday of the month: Yahoo rounds to the month end
    ends = (("2024-09-29", "2025-09-27"), ("2025-09-28", "2026-09-26"))
    return {concept: {"units": {unit: [{"start": s, "end": e, "val": v, "form": form, "fp": "FY", "filed": e}
                                       for (s, e), v in zip(ends, values)]}}}


def sec_returns(monkeypatch, *concepts):
    async def tickers():
        return {"AAPL": {"cik": 1, "name": "Apple", "ticker": "AAPL"}}

    async def facts(_):
        if not concepts:
            raise UpstreamError("sec", "HTTP 403", 403)
        return {"facts": {"us-gaap": {k: v for c in concepts for k, v in c.items()}}}

    monkeypatch.setattr(sec, "ticker_map", tickers)
    monkeypatch.setattr(sec, "company_facts", facts)


async def test_revenue_is_rebuilt_from_yahoos_own_lines(monkeypatch):
    """TotalEnergies: OperatingRevenue includes excise taxes, cost of revenue + gross profit does not."""
    yahoo_returns(monkeypatch, series("TotalRevenue"), series("OperatingRevenue", 214, 201),
                  series("CostOfRevenue", 140, 130), series("GrossProfit", 55, 52))
    f = await yahoo.fundamentals("TTE.PA")
    assert f["statements"]["income"]["TotalRevenue"] == {P1: 195, P2: 182}
    assert "gross profit" in f["line_sources"]["TotalRevenue"]


async def test_yahoo_revenue_is_kept_when_present(monkeypatch):
    yahoo_returns(monkeypatch, series("TotalRevenue", 1, 2), series("CostOfRevenue", 5, 5), series("GrossProfit", 5, 5))
    f = await yahoo.fundamentals("X")
    assert f["statements"]["income"]["TotalRevenue"] == {P1: 1, P2: 2} and f["line_sources"] == {}


async def test_missing_eps_comes_from_sec_and_is_labelled(monkeypatch):
    yahoo_returns(monkeypatch, series("CostOfRevenue", 60, 70), series("GrossProfit", 40, 50),
                  series("DilutedEPS"), series("NetIncome", 10, 12))
    sec_returns(monkeypatch, gaap("EarningsPerShareDiluted", "USD/shares", 7.46, 8.98))
    env = await equity.financials("AAPL", "annual")
    d = env["data"]
    assert d["statements"]["income"]["DilutedEPS"] == {P1: 7.46, P2: 8.98}
    assert d["ratios"][P2]["eps_diluted"] == 8.98
    assert d["line_sources"]["DilutedEPS"].startswith("SEC EDGAR")
    assert not d["line_sources"]["TotalRevenue"].startswith("SEC")
    assert "SEC EDGAR" in env["provenance"]["source"] and "DilutedEPS" in env["provenance"]["note"]


async def test_sec_revenue_only_when_yahoo_has_no_equivalent(monkeypatch):
    """Banks have no cost of revenue: official SEC revenue rather than Yahoo's OperatingRevenue."""
    yahoo_returns(monkeypatch, series("OperatingRevenue", 90, 99), series("NetIncome", 10, 12))
    sec_returns(monkeypatch, gaap("Revenues", "USD", 100, 110))
    d = (await equity.financials("AAPL", "annual"))["data"]
    assert d["statements"]["income"]["TotalRevenue"] == {P1: 100, P2: 110}
    assert d["line_sources"]["TotalRevenue"].startswith("SEC EDGAR")


async def test_operating_revenue_is_the_labelled_last_resort(monkeypatch):
    yahoo_returns(monkeypatch, series("OperatingRevenue", 90, 99, cur="EUR"))
    sec_returns(monkeypatch)
    d = (await equity.financials("BNP.PA", "annual"))["data"]
    assert d["statements"]["income"]["TotalRevenue"] == {P1: 90, P2: 99}
    assert "operating revenue" in d["line_sources"]["TotalRevenue"].lower()


async def test_sec_values_in_another_currency_are_refused(monkeypatch):
    yahoo_returns(monkeypatch, series("NetIncome", 10, 12))
    sec_returns(monkeypatch, gaap("EarningsPerShareDiluted", "CNY/shares", 7.46, 8.98))
    assert "DilutedEPS" not in (await equity.financials("AAPL", "annual"))["data"]["statements"]["income"]


async def test_statements_survive_a_sec_failure(monkeypatch):
    yahoo_returns(monkeypatch, series("NetIncome", 10, 12))
    sec_returns(monkeypatch)
    d = (await equity.financials("AAPL", "annual"))["data"]
    assert d["statements"]["income"]["NetIncome"] == {P1: 10, P2: 12} and "DilutedEPS" not in d["statements"]["income"]


@pytest.mark.parametrize("form,foreign", [("10-K", False), ("20-F", True)])
def test_foreign_issuers_are_recognised(form, foreign):
    f = {"facts": {"us-gaap": gaap("Revenues", "USD", 1, 2, form=form)}}
    assert sec.extract_facts(f)["foreign_issuer"] is foreign


class TestMissingYear:
    """Arista: Yahoo gives no cost of revenue for the last year only, so the rebuilt revenue stops one year early."""

    def yahoo_gives(self, monkeypatch, *operating, first=100, cur="USD"):
        yahoo_returns(monkeypatch, series("CostOfRevenue", first * 0.6, None, cur=cur),
                      series("GrossProfit", first * 0.4, 50, cur=cur), series("DilutedEPS", 1, 1, cur=cur),
                      *([series("OperatingRevenue", *operating, cur=cur)] if operating else []))

    async def revenue(self, symbol="AAPL"):
        env = await equity.financials(symbol, "annual")
        d = env["data"]
        return d["statements"]["income"]["TotalRevenue"], d["line_sources"]["TotalRevenue"], env

    async def test_comes_from_sec_and_is_labelled(self, monkeypatch):
        self.yahoo_gives(monkeypatch, 100, 111)
        sec_returns(monkeypatch, gaap("Revenues", "USD", 100.5, 110))
        line, source, env = await self.revenue()
        assert line == {P1: 100, P2: 110}  # SEC before OperatingRevenue, and the value already there is not replaced
        assert source == f"Yahoo Finance: cost of revenue + gross profit; {P2} from SEC EDGAR: Revenues [USD]"
        assert env["data"]["ratios"][P2]["revenue"] == 110
        assert "SEC EDGAR" in env["provenance"]["source"] and P2 in env["provenance"]["note"]
        assert (await self.revenue())[:2] == (line, source)  # the cached statements are not altered

    @pytest.mark.parametrize("sec_first,expected", [(101, {P1: 100, P2: 110}), (101.1, {P1: 100})])
    async def test_needs_a_common_year_within_one_percent(self, monkeypatch, sec_first, expected):
        self.yahoo_gives(monkeypatch)
        sec_returns(monkeypatch, gaap("Revenues", "USD", sec_first, 110))
        assert (await self.revenue())[0] == expected

    async def test_comes_from_operating_revenue_when_sec_disagrees(self, monkeypatch):
        self.yahoo_gives(monkeypatch, 100, 111)
        sec_returns(monkeypatch, gaap("Revenues", "USD", 125, 140))
        line, source, env = await self.revenue()
        assert line == {P1: 100, P2: 111}
        assert source.endswith(f"; {P2} from Yahoo Finance: operating revenue")
        assert "SEC" not in env["provenance"]["source"]

    async def test_stays_empty_when_no_source_gives_the_same_figure(self, monkeypatch):
        """Philip Morris: OperatingRevenue includes excise taxes (80.7 against 31.8 billion)."""
        self.yahoo_gives(monkeypatch, 254, 280)
        sec_returns(monkeypatch, gaap("Revenues", "USD", 125, 140))
        line, source, env = await self.revenue()
        assert line == {P1: 100}
        assert source == "Yahoo Finance: cost of revenue + gross profit"
        assert env["data"]["ratios"][P2]["revenue"] is None

    async def test_stays_empty_without_a_common_year(self, monkeypatch):
        self.yahoo_gives(monkeypatch, None, 111)
        sec_returns(monkeypatch)
        assert (await self.revenue())[0] == {P1: 100}

    async def test_a_common_zero_proves_nothing(self, monkeypatch):
        self.yahoo_gives(monkeypatch, 0, 111, first=0)
        sec_returns(monkeypatch)
        assert (await self.revenue())[0] == {P1: 0}

    async def test_ignores_sec_values_in_another_currency(self, monkeypatch):
        self.yahoo_gives(monkeypatch)
        sec_returns(monkeypatch, gaap("Revenues", "CNY", 100, 110))
        assert (await self.revenue())[0] == {P1: 100}

    async def test_outside_the_us_only_operating_revenue_is_used(self, monkeypatch):
        self.yahoo_gives(monkeypatch, 100, 111, cur="EUR")
        sec_returns(monkeypatch, gaap("Revenues", "EUR", 100, 110))
        assert (await self.revenue("MC.PA"))[0] == {P1: 100, P2: 111}

    async def test_yahoos_own_line_is_completed_too(self, monkeypatch):
        yahoo_returns(monkeypatch, series("TotalRevenue", None, 110), series("OperatingRevenue", 100, 110),
                      series("DilutedEPS", 1, 1))
        sec_returns(monkeypatch)
        line, source, _ = await self.revenue()
        assert line == {P1: 100, P2: 110} and source == f"Yahoo Finance; {P1} from Yahoo Finance: operating revenue"
