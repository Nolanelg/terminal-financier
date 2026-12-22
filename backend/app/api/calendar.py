from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException

from app.services import calendar as cal

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


@router.get("")
async def calendar(start: str | None = None, end: str | None = None,
                   kinds: str = "economic,earnings,central_banks,own", region: str = "us"):
    d0, d1 = cal.default_range()
    try:
        s = date.fromisoformat(start) if start else d0
        e = date.fromisoformat(end) if end else d1
    except ValueError:
        raise HTTPException(400, "dates must be YYYY-MM-DD")
    if (e - s).days > 62 or e < s:
        raise HTTPException(400, "range must be 0-62 days")
    return await cal.calendar(s, e, set(kinds.split(",")), region)
