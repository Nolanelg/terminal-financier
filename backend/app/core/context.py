"""Process-wide singletons (cache) with test injection hooks."""
from __future__ import annotations

from app.core.cache import Cache
from app.core.db import get_db

_cache: Cache | None = None


def get_cache() -> Cache:
    global _cache
    if _cache is None:
        _cache = Cache(get_db())
    return _cache


def set_cache(cache: Cache | None) -> None:
    global _cache
    _cache = cache
