"""Two-level cache: in-memory TTL + persistent SQLite copy used as a stale fallback.

Behaviour of ``Cache.get_or_fetch``:
1. fresh value in memory or in SQLite -> returned (cached=True); a restart does not download it again
2. slow-moving data (ttl >= SWR_MIN_TTL) that expired less than SWR_MAX_AGE ago -> returned at once with its
   real collection date, and refreshed in the background (``refreshed`` tells the UI to reload)
3. otherwise the fetcher runs (concurrent callers for the same key share one call)
4. fetch OK               -> stored in memory and in SQLite
5. fetch fails            -> last known value (memory or SQLite) returned with stale=True
6. nothing known          -> the exception propagates (the API turns it into an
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

SWR_MIN_TTL = 3600  # never for quotes or intraday data: an old price must not be shown as the current one
SWR_MAX_AGE = 7 * 86400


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
        self.refreshed = 0  # background refreshes completed
        self._background: dict[str, asyncio.Task] = {}
        self._refresh_failed: set[str] = set()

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
        if hit := self._fresh(key, ttl):
            return hit
        async with self._lock(key):
            if hit := self._fresh(key, ttl):
                return hit
            if old := self._expired_but_usable(key, ttl):
                self._refresh_in_background(key, fetcher, persist)
                self.hits += 1
                return old[0], CacheMeta(cached=True, stale=False, stored_at=old[1])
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
            self._refresh_failed.discard(key)
            self.put(key, value, persist=persist)
            return value, CacheMeta(cached=False, stale=False, stored_at=time.time())

    def _fresh(self, key: str, ttl: float) -> tuple[Any, CacheMeta] | None:
        if ttl <= 0:
            return None
        hit = self.peek(key)
        if hit is None or time.time() - hit[1] >= ttl:
            return None
        self._mem[key] = hit
        self.hits += 1
        return hit[0], CacheMeta(cached=True, stale=False, stored_at=hit[1])

    def _expired_but_usable(self, key: str, ttl: float) -> tuple[Any, float] | None:
        # after a failed background refresh, the next call waits for the source so that the error is reported
        if ttl < SWR_MIN_TTL or key in self._refresh_failed:
            return None
        old = self.peek(key)
        return old if old is not None and time.time() - old[1] < SWR_MAX_AGE else None

    async def settle(self) -> None:
        """Wait for the background refreshes in progress (a failed one is logged, and reported by the next call)."""
        if self._background:
            await asyncio.wait(list(self._background.values()))

    def _refresh_in_background(self, key: str, fetcher: Callable[[], Awaitable[Any]], persist: bool) -> None:
        if key in self._background:
            return

        async def run() -> None:
            try:
                value = await fetcher()
            except Exception as exc:
                log.warning("background refresh failed for %s: %s", key, exc)
                self._refresh_failed.add(key)
            else:
                self.put(key, value, persist=persist)
                self.refreshed += 1
            finally:
                self._background.pop(key, None)

        self._background[key] = asyncio.create_task(run())
