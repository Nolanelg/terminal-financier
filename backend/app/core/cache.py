"""Two-level cache: in-memory TTL + persistent SQLite copy used as a stale fallback.

Behaviour of ``Cache.get_or_fetch``:
1. fresh value in memory  -> returned (cached=True)
2. otherwise the fetcher runs (concurrent callers for the same key share one call)
3. fetch OK               -> stored in memory and in SQLite
4. fetch fails            -> last known value (memory or SQLite) returned with stale=True
5. nothing known          -> the exception propagates (the API turns it into an
                             explicit "unavailable / error" response, never fake data)
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from app.core.db import Database

log = logging.getLogger(__name__)


@dataclass
class CacheMeta:
    cached: bool
    stale: bool
    stored_at: float
    error: str | None = None


class Cache:
    def __init__(self, db: Database | None = None, max_items: int = 5000):
        self._mem: dict[str, tuple[Any, float]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._db = db
        self.max_items = max_items
        self.hits = 0
        self.misses = 0

    def _lock(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = self._locks[key] = asyncio.Lock()
        return lock

    def peek(self, key: str) -> tuple[Any, float] | None:
        if key in self._mem:
            return self._mem[key]
        if self._db is not None:
            row = self._db.one("SELECT value, stored_at FROM cache WHERE key=?", (key,))
            if row:
                try:
                    return json.loads(row["value"]), row["stored_at"]
                except ValueError:
                    return None
        return None

    def put(self, key: str, value: Any, persist: bool = True) -> None:
        now = time.time()
        if len(self._mem) >= self.max_items:
            # drop the oldest 10 %
            for k, _ in sorted(self._mem.items(), key=lambda kv: kv[1][1])[: self.max_items // 10]:
                self._mem.pop(k, None)
        self._mem[key] = (value, now)
        if persist and self._db is not None:
            try:
                self._db.execute(
                    "INSERT INTO cache(key,value,stored_at) VALUES(?,?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, stored_at=excluded.stored_at",
                    (key, json.dumps(value, default=str), now),
                )
            except Exception as exc:  # pragma: no cover - persistence is best effort
                log.warning("cache persist failed for %s: %s", key, exc)

    def invalidate(self, prefix: str = "") -> int:
        keys = [k for k in self._mem if k.startswith(prefix)]
        for k in keys:
            self._mem.pop(k, None)
        if self._db is not None:
            self._db.execute("DELETE FROM cache WHERE key LIKE ?", (prefix + "%",))
        return len(keys)

    async def get_or_fetch(
        self,
        key: str,
        ttl: float,
        fetcher: Callable[[], Awaitable[Any]],
        persist: bool = True,
    ) -> tuple[Any, CacheMeta]:
        now = time.time()
        hit = self._mem.get(key)
        if hit and now - hit[1] < ttl:
            self.hits += 1
            return hit[0], CacheMeta(cached=True, stale=False, stored_at=hit[1])
        async with self._lock(key):
            hit = self._mem.get(key)
            if hit and time.time() - hit[1] < ttl:
                self.hits += 1
                return hit[0], CacheMeta(cached=True, stale=False, stored_at=hit[1])
            self.misses += 1
            try:
                value = await fetcher()
            except Exception as exc:
                old = self.peek(key)
                if old is not None:
                    log.warning("serving stale cache for %s after error: %s", key, exc)
                    self._mem[key] = (old[0], old[1])
                    return old[0], CacheMeta(cached=True, stale=True, stored_at=old[1], error=str(exc))
                raise
            self.put(key, value, persist=persist)
            return value, CacheMeta(cached=False, stale=False, stored_at=time.time())
