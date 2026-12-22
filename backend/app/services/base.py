"""Glue between providers, cache and provenance envelopes."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from fastapi import HTTPException

from app.core.context import get_cache
from app.core.provenance import Provenance, Status, Timeliness, envelope

HISTORY_NOTE = ("Yahoo refused live quotes: prices come from Yahoo's price history, at the time shown. "
                "Yahoo does not state their delay.")


async def cached(key: str, ttl: float, fn: Callable[[], Awaitable[Any]]) -> tuple[Any, dict]:
    value, meta = await get_cache().get_or_fetch(key, ttl, fn)
    return value, {"cached": meta.cached, "stale": meta.stale, "stored_at": meta.stored_at, "error": meta.error}


def apply_meta(prov: Provenance, meta: dict) -> Provenance:
    prov.cached = meta["cached"]
    prov.fetched_at = datetime.fromtimestamp(meta["stored_at"], tz=timezone.utc)
    if meta.get("from_history"):
        prov.source = prov.source.replace("Yahoo Finance prices", "Yahoo Finance").replace(
            "Yahoo Finance", "Yahoo price history")
        prov.timeliness, prov.delay_minutes = Timeliness.UNSPECIFIED, None
        prov.note = f"{HISTORY_NOTE} {prov.note or ''}".strip()
    if meta["stale"]:
        prov.status = Status.STALE
        prov.note = ((prov.note or "") + f" Upstream error, showing last good copy: {meta['error']}").strip()
    return prov


async def respond(key: str, ttl: float, fn: Callable[[], Awaitable[Any]], prov: Provenance) -> dict:
    """Fetch through the cache and wrap in an envelope; upstream failure without cache -> 503."""
    try:
        value, meta = await cached(key, ttl, fn)
    except Exception as exc:
        raise HTTPException(status_code=503, detail={
            "status": "error", "source": prov.source, "message": str(exc)[:300],
        }) from exc
    return envelope(value, apply_meta(prov, meta))


async def gather_safe(coros: dict[str, Awaitable[Any]]) -> tuple[dict[str, Any], dict[str, str]]:
    """Run several awaitables, return (results, errors) instead of failing everything."""
    keys = list(coros)
    res = await asyncio.gather(*coros.values(), return_exceptions=True)
    ok, err = {}, {}
    for k, r in zip(keys, res):
        if isinstance(r, BaseException):
            err[k] = str(r)[:200]
        else:
            ok[k] = r
    return ok, err


def ts_to_dt(ts: int | float | None) -> datetime | None:
    return datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
