from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services import etf

router = APIRouter(prefix="/api/etf", tags=["etf"])


@router.get("/universe")
async def universe():
    return await etf.universe()


@router.get("/compare")
async def compare(symbols: str):
    syms = [s.strip() for s in symbols.split(",") if s.strip()][:6]
    if not syms:
        raise HTTPException(400, "symbols required")
    return await etf.compare(syms)


@router.get("/{symbol}")
async def fund(symbol: str):
    return await etf.fund(symbol)
