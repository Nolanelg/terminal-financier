from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException

from app.core.db import get_db
from app.services import equity, insights

router = APIRouter(prefix="/api/equity", tags=["equity"])


@router.get("/{symbol}/profile")
async def profile(symbol: str):
    return await equity.profile(symbol)


@router.get("/{symbol}/financials")
async def financials(symbol: str, freq: str = "annual"):
    if freq not in ("annual", "quarterly"):
        raise HTTPException(400, "freq must be annual|quarterly")
    return await equity.financials(symbol, freq)


@router.get("/{symbol}/sec/filings")
async def sec_filings(symbol: str):
    return await equity.sec_filings(symbol)


@router.get("/{symbol}/sec/facts")
async def sec_facts(symbol: str, freq: str = "annual"):
    return await equity.sec_facts(symbol, freq == "annual")


@router.get("/{symbol}/peers")
async def peers(symbol: str):
    return await equity.peers(symbol)


@router.get("/{symbol}/news")
async def news(symbol: str):
    return await equity.news_for(symbol)


@router.get("/{symbol}/insights")
async def security_insights(symbol: str):
    return await insights.security(symbol)


@router.post("/screener")
async def screener(spec: dict = Body(...)):
    return await equity.screen(spec)


@router.get("/screener/meta")
async def screener_meta():
    return {"fields": {k: v[0] for k, v in equity.SCREEN_FIELDS.items()}, "regions": equity.REGIONS,
            "sectors": equity.SECTORS}


@router.get("/screens/saved")
async def saved_screens():
    return get_db().kv_list("screens")


@router.put("/screens/saved/{name}")
async def save_screen(name: str, spec: dict = Body(...)):
    get_db().kv_set("screens", name, spec)
    return {"ok": True}


@router.delete("/screens/saved/{name}")
async def delete_screen(name: str):
    get_db().kv_delete("screens", name)
    return {"ok": True}
