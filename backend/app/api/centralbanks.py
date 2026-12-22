from __future__ import annotations

from fastapi import APIRouter

from app.services import centralbanks

router = APIRouter(prefix="/api/centralbanks", tags=["central banks"])


@router.get("")
async def overview():
    return await centralbanks.overview()
