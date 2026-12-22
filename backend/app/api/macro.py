from __future__ import annotations

from fastapi import APIRouter

from app.services import macro

router = APIRouter(prefix="/api/macro", tags=["economic data"])


@router.get("/catalog")
async def catalog():
    return macro.catalog()


@router.get("/series/{series_id}")
async def series(series_id: str, start: str | None = None):
    return await macro.series(series_id, start)


@router.get("/dashboard/{country}")
async def dashboard(country: str):
    return await macro.dashboard(country)


@router.get("/compare/{indicator}")
async def compare(indicator: str):
    return await macro.compare_imf(indicator)
