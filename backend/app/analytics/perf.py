"""Pure performance / risk / technical computations (no I/O; fully unit-tested).

Conventions
-----------
* ``bars`` are dicts with ``t`` (unix seconds, UTC) and ``c`` (close), ascending.
* Period returns use the last close *on or before* the reference date
  (e.g. 1W = vs. the close 7 calendar days earlier), expressed in percent.
* YTD uses the last close of the previous calendar year.
* Volatility is annualised with sqrt(252) from daily log returns (sqrt(365) for crypto, which trades 7 days a week).
"""
from __future__ import annotations

import bisect
import math
from datetime import datetime, timedelta, timezone
from typing import Iterable, Sequence

import numpy as np

WINDOWS = {"1W": 7, "1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 365 * 3, "5Y": 365 * 5}


def _close_on_or_before(ts: Sequence[int], closes: Sequence[float], target: int) -> float | None:
    i = bisect.bisect_right(ts, target) - 1
    return closes[i] if i >= 0 else None


def pct(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return (a / b - 1.0) * 100.0


def period_returns(bars: list[dict], last_price: float | None = None, now: datetime | None = None) -> dict:
    """Returns {"1W": %, "1M": %, ..., "YTD": %} computed from daily bars."""
    if not bars:
        return {}
    ts = [b["t"] for b in bars]
    cl = [b["c"] for b in bars]
    last = last_price if last_price is not None else cl[-1]
    ref = datetime.fromtimestamp(ts[-1], tz=timezone.utc) if now is None else now
    out: dict[str, float | None] = {}
    first_ts = ts[0]
    for k, days in WINDOWS.items():
        target = int((ref - timedelta(days=days)).timestamp())
        out[k] = pct(last, _close_on_or_before(ts, cl, target)) if target >= first_ts - 86400 * 4 else None
    ystart = int(datetime(ref.year, 1, 1, tzinfo=timezone.utc).timestamp()) - 1
    out["YTD"] = pct(last, _close_on_or_before(ts, cl, ystart)) if ystart >= first_ts else None
    return out


def log_returns(closes: Sequence[float]) -> np.ndarray:
    a = np.asarray([c for c in closes if c is not None and c > 0], dtype=float)
    if len(a) < 2:
        return np.array([])
    return np.diff(np.log(a))


def annualized_vol(closes: Sequence[float], periods: int = 252) -> float | None:
    r = log_returns(closes)
    if len(r) < 10:
        return None
    return float(np.std(r, ddof=1) * math.sqrt(periods) * 100)


def max_drawdown(values: Sequence[float]) -> dict:
    """Max drawdown in % with peak / trough indices."""
    peak_v, peak_i = -math.inf, 0
    mdd, out = 0.0, {"max_drawdown": 0.0, "peak": None, "trough": None}
    for i, v in enumerate(values):
        if v is None:
            continue
        if v > peak_v:
            peak_v, peak_i = v, i
        if peak_v > 0:
            dd = v / peak_v - 1
            if dd < mdd:
                mdd = dd
                out = {"max_drawdown": dd * 100, "peak": peak_i, "trough": i}
    return out


def drawdown_series(values: Sequence[float]) -> list[float]:
    peak = -math.inf
    out = []
    for v in values:
        peak = max(peak, v)
        out.append((v / peak - 1) * 100 if peak > 0 else 0.0)
    return out


def sma(values: Sequence[float], n: int) -> list[float | None]:
    out: list[float | None] = []
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def rsi(values: Sequence[float], n: int = 14) -> float | None:
    if len(values) <= n:
        return None
    d = np.diff(np.asarray(values, dtype=float))
    gains = np.where(d > 0, d, 0.0)
    losses = np.where(d < 0, -d, 0.0)
    ag = gains[:n].mean()
    al = losses[:n].mean()
    for g, l in zip(gains[n:], losses[n:]):  # Wilder smoothing
        ag = (ag * (n - 1) + g) / n
        al = (al * (n - 1) + l) / n
    if al == 0:
        return 100.0
    return float(100 - 100 / (1 + ag / al))


def zscore_of_move(closes: Sequence[float], change_pct: float | None, lookback: int = 252) -> float | None:
    """How unusual is the DISPLAYED day change vs. the trailing distribution of daily returns.

    The last bar of a daily history can be older than the live quote, so its own return may belong to another
    session (even with the opposite sign): the change shown next to the score is the one that must be scored.
    """
    if change_pct is None or change_pct <= -100:
        return None
    r = log_returns(closes)
    if len(r) < 30:
        return None
    hist = r[-lookback - 1 : -1]
    sd = np.std(hist, ddof=1)
    if sd == 0:
        return None
    return float((math.log1p(change_pct / 100) - hist.mean()) / sd)


def yield_change_bp(level: float | None, relative_pct: float | None) -> float | None:
    """Change of a yield in basis points, from its level now and its relative change in percent."""
    if level is None or relative_pct is None or relative_pct <= -100:
        return None
    return (level - level / (1 + relative_pct / 100)) * 100


def align_series(series: dict[str, list[dict]]) -> tuple[list[int], dict[str, list[float]]]:
    """Inner-join several bar lists on their (UTC day) date. Returns dates and aligned closes."""
    by_day: dict[str, dict[int, float]] = {}
    for name, bars in series.items():
        by_day[name] = {b["t"] // 86400: b["c"] for b in bars if b.get("c") is not None}
    common = set.intersection(*(set(d) for d in by_day.values())) if by_day else set()
    days = sorted(common)
    return [d * 86400 for d in days], {n: [by_day[n][d] for d in days] for n in by_day}


def correlation_matrix(aligned: dict[str, list[float]]) -> dict:
    names = list(aligned)
    rets = [log_returns(aligned[n]) for n in names]
    if not names or min((len(r) for r in rets), default=0) < 10:
        return {"names": names, "matrix": []}
    m = np.corrcoef(np.vstack(rets))
    return {"names": names, "matrix": [[round(float(x), 4) for x in row] for row in m]}


def beta(asset: Sequence[float], bench: Sequence[float]) -> float | None:
    ra, rb = log_returns(asset), log_returns(bench)
    n = min(len(ra), len(rb))
    if n < 20:
        return None
    ra, rb = ra[-n:], rb[-n:]
    vb = np.var(rb, ddof=1)
    return float(np.cov(ra, rb, ddof=1)[0, 1] / vb) if vb else None


def sharpe(values: Sequence[float], rf_annual_pct: float = 0.0, periods: int = 252) -> float | None:
    r = log_returns(values)
    if len(r) < 20:
        return None
    ex = r - rf_annual_pct / 100 / periods
    sd = np.std(ex, ddof=1)
    return float(ex.mean() / sd * math.sqrt(periods)) if sd else None


def hhi(weights: Iterable[float]) -> float:
    """Herfindahl-Hirschman index of concentration on weights (fractions). 1/N .. 1."""
    w = [x for x in weights if x and x > 0]
    s = sum(w)
    return sum((x / s) ** 2 for x in w) if s else 0.0


def normalize(values: Sequence[float], base: float = 100.0) -> list[float]:
    if not values or not values[0]:
        return []
    return [v / values[0] * base for v in values]
