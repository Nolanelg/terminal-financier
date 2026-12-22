from __future__ import annotations

import json

from fastapi import APIRouter, Body, HTTPException

from app.core.db import get_db

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


@router.get("")
async def list_ws():
    return [{**r, "layout": json.loads(r["layout"])} for r in get_db().query("SELECT * FROM workspaces ORDER BY name")]


@router.put("/{ws_id}")
async def save(ws_id: str, body: dict = Body(...)):
    if not body.get("name") or "layout" not in body:
        raise HTTPException(400, "name and layout required")
    blob = json.dumps(body["layout"])
    if len(blob) > 500_000:
        raise HTTPException(413, "layout too large")
    get_db().execute("INSERT INTO workspaces(id,name,layout,updated_at) VALUES(?,?,?,datetime('now')) "
                     "ON CONFLICT(id) DO UPDATE SET name=excluded.name, layout=excluded.layout, "
                     "updated_at=excluded.updated_at", (ws_id, body["name"], blob))
    return {"ok": True}


@router.delete("/{ws_id}")
async def delete(ws_id: str):
    get_db().execute("DELETE FROM workspaces WHERE id=?", (ws_id,))
    return {"ok": True}
