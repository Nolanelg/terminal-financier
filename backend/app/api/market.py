from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.services import market

router = APIRouter(prefix="/api/market", tags=["market"])

RANGES = {"1d", "5d", "1mo", "3mo", "6mo", "ytd", "1y", "2y", "5y", "10y", "max"}
INTERVALS = {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "3mo"}


@router.get("/monitor/{group}")
async def monitor(group: str):
    try:
        return await market.monitor(group)
    except KeyError:
        raise HTTPException(404, f"unknown group {group}; one of {sorted(market.GROUPS)}")


@router.get("/heatmap/{universe}")
async def heatmap(universe: str):
    try:
        return await market.heatmap(universe)
    except KeyError:
        raise HTTPException(404, "universe must be world | sectors_us | us_megacaps | cac40")


@router.get("/history/{symbol}")
async def history(symbol: str, range: str = "1y", interval: str = "1d"):
    if range not in RANGES or interval not in INTERVALS:
        raise HTTPException(400, f"range in {sorted(RANGES)}, interval in {sorted(INTERVALS)}")
    return await market.history(symbol, range, interval)


@router.get("/quotes")
async def quotes(symbols: str = Query(..., description="comma separated")):
    syms = [s.strip() for s in symbols.split(",") if s.strip()][:100]
    return await market.quotes_env(syms)


@router.get("/compare")
async def compare(symbols: str, range: str = "1y", window: int | None = None):
    syms = [s.strip() for s in symbols.split(",") if s.strip()][:12]
    if len(syms) < 1:
        raise HTTPException(400, "symbols required")
    if window not in (None, 30, 90):
        raise HTTPException(400, "window must be 30 or 90")
    return await market.compare(syms, range, window)


@router.get("/search")
async def search(q: str = Query(..., min_length=1, max_length=60)):
    return await market.search(q)


@router.get("/fx/matrix")
async def fx_matrix():
    return await market.fx_matrix()


@router.get("/commodities/spot")
async def commodity_spot():
    return await market.commodity_spot()
