from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services import crypto

router = APIRouter(prefix="/api/crypto", tags=["crypto"])


@router.get("/markets")
async def markets(vs: str = "usd", n: int = 100):
    if vs not in ("usd", "eur", "btc"):
        raise HTTPException(400, "vs must be usd|eur|btc")
    return await crypto.markets(vs, min(max(n, 10), 250))


@router.get("/global")
async def global_stats():
    return await crypto.global_stats()


@router.get("/sentiment")
async def sentiment():
    return await crypto.sentiment()


@router.get("/chart/{coin_id}")
async def chart(coin_id: str, days: str = "365", vs: str = "usd"):
    if days not in ("1", "7", "30", "90", "180", "365"):
        raise HTTPException(400, "days in 1|7|30|90|180|365 (public API limit)")
    return await crypto.chart(coin_id, days, vs)
