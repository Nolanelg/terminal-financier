from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services import rates

router = APIRouter(prefix="/api/rates", tags=["fixed income"])


@router.get("/curve/{country}")
async def curve(country: str):
    if country not in rates.CURVES:
        raise HTTPException(404, f"country in {list(rates.CURVES)}")
    return await rates.curve(country)


@router.get("/sovereigns")
async def sovereigns():
    return await rates.sovereigns()


@router.get("/key")
async def key_rates():
    return await rates.key_rates()
