from __future__ import annotations

from fastapi import APIRouter

from app.services import news

router = APIRouter(prefix="/api/news", tags=["news"])


@router.get("")
async def feed(q: str | None = None, asset: str | None = None, country: str | None = None,
               sector: str | None = None, source: str | None = None, category: str | None = None,
               symbol: str | None = None, hours: int = 72, limit: int = 200, gdelt: bool = False):
    return await news.feed(q, asset, country, sector, source, category, symbol, hours, min(limit, 500), gdelt)
