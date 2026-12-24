"""Cache: what survives a restart, and what is refreshed in the background."""
import asyncio
import time

import pytest

from app.core import cache as cache_module
from app.core.cache import Cache
from app.core.db import Database

HOUR = 3600


async def never():
    raise AssertionError("the source must not be called")


def aged(db, key, age):
    db.execute("UPDATE cache SET stored_at=? WHERE key=?", (time.time() - age, key))


@pytest.fixture
def db():
    d = Database(":memory:")
    Cache(d).put("k", {"v": 1})
    return d


async def test_fresh_copy_is_read_from_disk_after_a_restart(db):
    v, m = await Cache(db).get_or_fetch("k", HOUR, never)
    assert v == {"v": 1} and m.cached and not m.stale


async def test_expired_slow_data_is_served_then_refreshed(db):
    aged(db, "k", 5 * HOUR)
    c = Cache(db)

    async def new():
        return {"v": 2}

    v, m = await c.get_or_fetch("k", HOUR, new)
    assert v == {"v": 1} and time.time() - m.stored_at > 4 * HOUR  # real collection date, not "now"
    await asyncio.gather(*c._background.values())
    assert c.refreshed == 1
    assert (await c.get_or_fetch("k", HOUR, never))[0] == {"v": 2}


@pytest.mark.parametrize("ttl,age", [(30, 60), (HOUR, cache_module.SWR_MAX_AGE + 60)])
async def test_quotes_and_very_old_data_wait_for_the_source(db, ttl, age):
    aged(db, "k", age)

    async def new():
        return {"v": 2}

    assert (await Cache(db).get_or_fetch("k", ttl, new))[0] == {"v": 2}


async def test_failed_background_refresh_is_reported_by_the_next_call(db):
    aged(db, "k", 5 * HOUR)
    c = Cache(db)

    async def boom():
        raise RuntimeError("down")

    await c.get_or_fetch("k", HOUR, boom)
    await asyncio.gather(*c._background.values())
    v, m = await c.get_or_fetch("k", HOUR, boom)
    assert v == {"v": 1} and m.stale and "down" in m.error
