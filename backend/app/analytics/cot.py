"""Calculations on the CFTC positions of one category of traders in one contract.

``points`` = reports in date order: {"date": "YYYY-MM-DD", "net": buyers minus sellers, "oi": open interest}.
"""
from __future__ import annotations

from datetime import date, timedelta

YEARS = 3
MIN_REPORTS = 140  # three years hold at least 156 reports: below this, too many are missing to rank the position
WEEK, WEEK_TOLERANCE = 7, 3  # reports are 2 to 8 days apart (two a week since December 2026, holidays)


def window_start(last: str) -> str:
    d = date.fromisoformat(last)
    return (d.replace(year=d.year - YEARS, day=28) if (d.month, d.day) == (2, 29) else d.replace(year=d.year - YEARS)).isoformat()


def share(net: float, oi: float | None) -> float | None:
    return net / oi * 100 if oi else None


def _week_before(points: list[dict]) -> dict | None:
    """Report closest to seven days before the last one; None if there is none within three days of that."""
    target = date.fromisoformat(points[-1]["date"]) - timedelta(days=WEEK)
    off = [(abs((date.fromisoformat(p["date"]) - target).days), p) for p in points[:-1]]
    gap, p = min(off, key=lambda x: x[0], default=(WEEK, None))
    return p if gap <= WEEK_TOLERANCE else None


def summary(points: list[dict]) -> dict:
    """Latest position. Rank: 0 = lowest net position of the last three years, 100 = highest."""
    last = points[-1]
    before = _week_before(points)
    out = {"net": last["net"], "net_pct_oi": share(last["net"], last["oi"]),
           "change_1w": last["net"] - before["net"] if before else None, "change_from": before["date"] if before else None,
           "rank_3y": None, "low_3y": None, "high_3y": None}
    start = window_start(last["date"])
    recent = [p for p in points if p["date"] >= start]
    covered = date.fromisoformat(points[0]["date"]) <= date.fromisoformat(start) + timedelta(days=WEEK + 1)
    if covered and len(recent) >= MIN_REPORTS:
        low, high = min(recent, key=lambda p: p["net"]), max(recent, key=lambda p: p["net"])
        if high["net"] > low["net"]:
            out["rank_3y"] = (last["net"] - low["net"]) / (high["net"] - low["net"]) * 100
            out["low_3y"], out["high_3y"] = ({"date": p["date"], "net": p["net"]} for p in (low, high))
    return out
