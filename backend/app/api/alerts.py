from __future__ import annotations

from fastapi import APIRouter, Body

from app.services import alerts

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
async def list_alerts():
    return alerts.list_alerts()


@router.post("")
async def create(body: dict = Body(...)):
    return alerts.create_alert(body.get("kind", ""), body.get("symbol"), body.get("params") or {}, body.get("label"),
                               bool(body.get("repeat")))


@router.patch("/{aid}")
async def update(aid: int, body: dict = Body(...)):
    alerts.update_alert(aid, body)
    return {"ok": True}


@router.delete("/{aid}")
async def delete(aid: int):
    alerts.delete_alert(aid)
    return {"ok": True}


@router.get("/events")
async def events(unseen: bool = False, limit: int = 100):
    return alerts.events(limit, unseen)


@router.post("/events/seen")
async def seen(body: dict = Body(default={})):
    alerts.mark_seen(body.get("ids"))
    return {"ok": True}


@router.post("/evaluate")
async def evaluate():
    return {"fired": await alerts.evaluate_all()}
