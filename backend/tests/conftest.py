import os
import tempfile

import pytest

# Tests run offline by default: providers raise instead of hitting the network.
os.environ.setdefault("TF_OFFLINE", "true")
os.environ.setdefault("TF_ALERTS_ENABLED", "false")
os.environ.setdefault("TF_DATA_DIR", tempfile.mkdtemp(prefix="tf-test-"))


@pytest.fixture(autouse=True)
def fresh_state(request):
    """Fresh in-memory DB, cache and HTTP client for every test."""
    from app.config import get_settings
    from app.core import context, db, http

    get_settings.cache_clear()
    if "live" in request.keywords:
        os.environ["TF_OFFLINE"] = "false"
        get_settings.cache_clear()
    from app.providers import yahoo

    yahoo._crumb = yahoo._Crumb()  # asyncio primitives are bound to one event loop
    db.set_db(db.Database(":memory:"))
    context.set_cache(None)
    http.set_http(None)
    yield
    if "live" in request.keywords:
        os.environ["TF_OFFLINE"] = "true"
        get_settings.cache_clear()
    http.set_http(None)
    context.set_cache(None)
    db.set_db(None)


def bars_from(closes, start=1_700_000_000, step=86_400):
    return [{"t": start + i * step, "c": c, "o": c, "h": c, "l": c, "v": 0} for i, c in enumerate(closes)]
