from __future__ import annotations

from fastapi import APIRouter

from app.services import cot

router = APIRouter(prefix="/api/cot", tags=["positioning"])


@router.get("")
async def report():
    return await cot.report()
