from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Body

from app.config import get_settings
from app.core.context import get_cache
from app.core.db import get_db
from app.core.registry import registry
from app.services import insights

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health():
    c = get_cache()
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat(), "offline": get_settings().offline,
            "cache": {"hits": c.hits, "misses": c.misses, "refreshed": c.refreshed}}


@router.get("/sources")
async def sources():
    from app.providers import yahoo
    from app.services.news import FEED_STATUS

    rows = registry.all()
    for r in rows:
        if r["id"] == "yahoo" and yahoo.refusal():
            r["health"], r["details"] = "partial", [yahoo.refusal()]
        if r["id"] == "rss" and FEED_STATUS:
            failing = [f for f in FEED_STATUS.values() if not f["ok"]]
            r["details"] = [f"{f['name']}: {f['error']}" for f in failing]
            r["feeds_ok"] = sum(1 for f in FEED_STATUS.values() if f["ok"])
            r["feeds_total"] = len(FEED_STATUS)
            if failing and r["feeds_ok"]:
                r["health"] = "partial"  # most feeds work, a few don't
            elif not failing:
                r["health"] = "ok"
    return rows


@router.post("/cache/clear")
async def clear_cache(body: dict = Body(default={})):
    return {"cleared": get_cache().invalidate(body.get("prefix", ""))}


@router.get("/settings/{key}")
async def get_setting(key: str):
    return {"key": key, "value": get_db().kv_get("settings", key)}


@router.put("/settings/{key}")
async def put_setting(key: str, body: dict = Body(...)):
    get_db().kv_set("settings", key, body.get("value"))
    return {"ok": True}


@router.get("/briefing")
async def briefing():
    return await insights.briefing()


@router.get("/briefing/agenda")
async def briefing_agenda():
    return await insights.agenda()
