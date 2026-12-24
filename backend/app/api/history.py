from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services import history as svc

router = APIRouter(prefix="/api/history", tags=["history"])


@router.get("")
async def overview():
    return svc.recorder.overview()


@router.get("/{day}")
async def snapshot(day: str):
    if snap := svc.load(day):
        return snap
    raise HTTPException(404, f"no snapshot on {day}")


@router.get("/{day}/since")
async def since(day: str):
    try:
        return await svc.since(day)
    except KeyError:
        raise HTTPException(404, f"no snapshot on {day}")
