"""The WACC tab reads its risk-free rate in the ``long`` column of these curves: it must be the 10-year point."""
import pytest

from app.providers import stats
from app.services import rates

DAY = "2026-12-23"


@pytest.mark.parametrize("country", ["US", "EA", "UK"])
async def test_the_long_rate_of_each_curve_is_the_10_year_point(monkeypatch, country):
    curve = {"US": {"2 Yr": 4.1, "10 Yr": 5.04, "30 Yr": 5.4}, "EA": {"2Y": 2.5, "10Y": 3.12, "30Y": 3.6},
             "UK": {"5Y": 4.6, "10Y": 4.97, "20Y": 5.6}}[country]

    async def history():
        return [{"date": "2026-12-22", "curve": {**curve, next(t for t in curve if t.startswith("10")): 1.0}},
                {"date": DAY, "curve": curve}]

    title, pid, src, url, _, years, note = rates.CURVES[country]
    monkeypatch.setitem(rates.CURVES, country, (title, pid, src, url, history, years, note))
    env = await rates.curve(country)
    assert env["data"]["country"] == country and env["provenance"]["source"] == src
    assert env["data"]["history"][-1]["date"] == DAY
    assert env["data"]["history"][-1]["long"] == {"US": 5.04, "EA": 3.12, "UK": 4.97}[country]


def test_the_british_point_is_the_10_year_series_of_the_bank_of_england():
    assert rates.BOE_TENORS["IUDMNZC"] == ("10Y", 10)
    assert "10Y" in rates.ECB_TENORS and stats.TENOR_YEARS["10 Yr"] == 10
