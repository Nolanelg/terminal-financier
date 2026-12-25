"""Historical value at risk of a portfolio (pure computations, no I/O; unit-tested).

* Return of a day: sum of (current weight x return of each position), prices converted into the base currency.
* VaR at 95 % (99 %): the smallest loss that at most 5 % (1 %) of the days exceeded. With 500 days, 25 (5) are worse.
* Loss beyond: average loss of those worse days (expected shortfall).
"""
from __future__ import annotations

import bisect
from typing import Sequence

LEVELS = (95, 99)
MIN_RETURNS = 250  # about one year: below, the 1 % of worst days is one or two days
MAX_LEFT_OUT = 0.05  # share of the portfolio that can be left out (no price, history too short...)
MAX_FX_AGE = 7  # days


def tail(returns: Sequence[float], level: int) -> dict:
    """VaR and average loss beyond, as positive fractions (0 when even those days are gains)."""
    losses = sorted((-r for r in returns), reverse=True)
    k = len(losses) * (100 - level) // 100
    return {"level": level, "var": max(losses[k], 0.0), "beyond": max(sum(losses[:k]) / k, 0.0) if k else None,
            "days_beyond": k}


def in_base(closes: dict[int, float], fx: dict[int, float] | None) -> dict[int, float]:
    """Closes by day in the base currency, at the rate of the day or the last one before (``fx``: None if not needed)."""
    if fx is None:
        return dict(closes)
    days = sorted(fx)
    out = {}
    for d, c in closes.items():
        i = bisect.bisect_right(days, d) - 1
        if i >= 0 and d - days[i] <= MAX_FX_AGE:
            out[d] = c * fx[days[i]]
    return out


def portfolio_returns(prices: dict[str, dict[int, float]], weights: dict[str, float]) -> tuple[list[int], list[float]]:
    """Days common to all positions, and return of the portfolio between each of them and the one before."""
    days = sorted(set.intersection(*(set(p) for p in prices.values())))
    return days, [sum(w * (prices[s][b] / prices[s][a] - 1) for s, w in weights.items()) for a, b in zip(days, days[1:])]
