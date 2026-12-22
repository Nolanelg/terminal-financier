"""Dividend discount model: the dividend must be in the unit of the price. Yahoo publishes the trailing dividend in the
currency of the statements and the announced one in that of the listing, both in pounds when the price is in pence."""
import pytest

from app.services.equity import dividend_per_share


@pytest.mark.parametrize(("rate", "trailing", "statements", "price", "expected"), [
    (1.2, 1.544, "USD", "GBp", 120),     # Shell: trailing in dollars, announced in pounds, price in pence
    (0.15, 0.148, "GBP", "GBp", 14.8),   # Tesco: pounds and pence
    (27.43, 1.72, "USD", "ZAc", 2743),   # BHP in Johannesburg: rand and cents
    (3.6, 4.066, "USD", "EUR", 3.6),     # TotalEnergies: trailing in dollars, price in euros
    (4.03, 28.0, "TWD", "USD", 4.03),    # TSMC: trailing per ordinary share, price of an ADR worth 5
    (1.08, 1.06, "USD", "USD", 1.06),    # Apple: unchanged
    (None, 1.06, "USD", "USD", 1.06),
    (1.08, None, "USD", "USD", 1.08),
])
def test_dividend_is_in_the_unit_of_the_price(rate, trailing, statements, price, expected):
    assert dividend_per_share(rate, trailing, statements, price)["amount"] == pytest.approx(expected)


def test_origin_of_a_dividend_in_another_unit_is_given():
    d = dividend_per_share(1.2, 1.544, "USD", "GBp")
    assert (d["basis"], d["published"], d["published_currency"], d["currency"]) == ("announced", 1.2, "GBP", "GBp")
    assert dividend_per_share(0.15, 0.148, "GBP", "GBp")["basis"] == "trailing"


@pytest.mark.parametrize(("rate", "trailing"), [(None, 1.544), (None, None)])
def test_dividend_that_cannot_be_compared_is_missing_not_guessed(rate, trailing):
    assert dividend_per_share(rate, trailing, "USD", "GBp") is None
