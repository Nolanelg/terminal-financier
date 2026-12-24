import math
from datetime import datetime, timezone

import pytest

from app.analytics import perf
from tests.conftest import bars_from


def test_pct_and_missing():
    assert perf.pct(110, 100) == pytest.approx(10)
    assert perf.pct(None, 100) is None
    assert perf.pct(1, 0) is None


def test_period_returns_uses_close_on_or_before():
    # daily closes 100..465 over 366 days ending 2024-12-31
    start = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp())
    closes = [100 + i for i in range(366)]
    bars = bars_from(closes, start)
    r = perf.period_returns(bars)
    last = closes[-1]
    assert r["1W"] == pytest.approx((last / closes[-8] - 1) * 100)
    assert r["1M"] == pytest.approx((last / closes[-31] - 1) * 100)
    # YTD: last close of previous year is not available -> first bar is on Jan 1 => None
    assert r["YTD"] is None
    assert r["3Y"] is None


def test_period_returns_ytd_with_prior_year():
    start = int(datetime(2023, 12, 1, tzinfo=timezone.utc).timestamp())
    bars = bars_from([100] * 31 + [120] * 10, start)  # Dec 2023 at 100, Jan 2024 at 120
    assert perf.period_returns(bars)["YTD"] == pytest.approx(20)


def test_volatility_of_constant_growth_is_zero():
    closes = [100 * 1.01 ** i for i in range(60)]
    assert perf.annualized_vol(closes) == pytest.approx(0, abs=1e-9)


def test_volatility_known_value():
    # alternating +/- returns of equal magnitude in log space
    closes = [100]
    for i in range(100):
        closes.append(closes[-1] * math.exp(0.01 if i % 2 == 0 else -0.01))
    sd = perf.annualized_vol(closes)
    assert sd == pytest.approx(0.01 * math.sqrt(252) * 100 * math.sqrt(100 / 99), rel=1e-3)


def test_max_drawdown():
    dd = perf.max_drawdown([100, 120, 90, 130, 65, 70])
    assert dd["max_drawdown"] == pytest.approx(-50)
    assert dd["peak"] == 3 and dd["trough"] == 4


def test_sma_and_rsi():
    assert perf.sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    assert perf.rsi(list(range(1, 40))) == 100.0
    assert perf.rsi([10] * 5) is None
    r = perf.rsi([1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2])
    assert 40 < r < 60


def test_zscore_flags_jump():
    closes = [100 * (1 + 0.001 * ((-1) ** i)) for i in range(300)] + [110]
    assert perf.zscore_of_move(closes, 10) > 5
    assert perf.zscore_of_move(closes, None) is None


def test_zscore_has_the_sign_of_the_displayed_move():
    # the last daily bar jumped, but the live quote shown to the user is down: the score must follow the quote
    closes = [100 * (1 + 0.001 * ((-1) ** i)) for i in range(300)] + [110]
    assert perf.zscore_of_move(closes, -1) < -2


def test_yield_change_in_basis_points():
    assert perf.yield_change_bp(5.0, 25.0) == pytest.approx(100)  # 4.00% -> 5.00%
    assert perf.yield_change_bp(5.0, None) is None


def test_align_correlation_beta():
    a = bars_from([100 * 1.01 ** i * (1 + 0.02 * ((-1) ** i)) for i in range(50)])
    b = bars_from([100 * 1.01 ** i * (1 + 0.02 * ((-1) ** i)) for i in range(50)])
    days, al = perf.align_series({"a": a, "b": b[5:]})
    assert len(days) == 45
    c = perf.correlation_matrix(al)
    assert c["matrix"][0][1] == pytest.approx(1.0)
    assert perf.beta(al["a"], al["b"]) == pytest.approx(1.0)


def test_hhi_and_normalize():
    assert perf.hhi([0.5, 0.5]) == pytest.approx(0.5)
    assert perf.hhi([1.0]) == 1.0
    assert perf.normalize([50, 75]) == [100, 150]
