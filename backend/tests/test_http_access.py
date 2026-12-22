"""The HTTP client identifies itself honestly: when a site refuses access, the source is shown as unavailable."""
import httpx
import pytest

from app.core import http as h
from app.core.db import get_db
from app.core.registry import PROVIDERS, Registry


@pytest.fixture
def registry(monkeypatch):
    """Fresh statistics: the global registry is shared by all tests."""
    import copy

    from app.core import registry as mod

    r = Registry(copy.deepcopy(PROVIDERS))
    monkeypatch.setattr(mod, "registry", r)
    return r


def client_with(handler) -> h.HttpClient:
    c = h.HttpClient()
    c.offline = False
    c._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return c


def test_no_profile_impersonates_another_software():
    assert set(h.UA_PROFILES) == {"terminal", "library"}
    for ua in h.UA_PROFILES.values():
        assert "TerminalFinancier" in ua or ua.startswith("python-httpx/")
        assert not any(x in ua for x in ("Chrome", "Safari", "AppleWebKit", "curl"))


@pytest.mark.parametrize("status", [403, 429])
async def test_refused_access_is_not_retried_under_another_identity(registry, status):
    seen = []

    def handler(req: httpx.Request):
        seen.append(req.headers["user-agent"])
        return httpx.Response(status)

    with pytest.raises(h.UpstreamError) as e:
        await client_with(handler).get("https://blocked.example/data", "yahoo", retries=0)
    assert e.value.status == status
    assert seen == [h.UA_PROFILES["terminal"]]


async def test_refused_source_is_shown_as_unavailable_until_it_answers_again(registry):
    status = 403
    c = client_with(lambda req: httpx.Response(status))
    with pytest.raises(h.UpstreamError):
        await c.get("https://blocked.example/data", "yahoo")
    assert registry.get("yahoo").to_dict()["health"] == "unavailable"
    status = 200
    await c.get("https://blocked.example/data", "yahoo")
    assert registry.get("yahoo").to_dict()["health"] == "ok"


async def test_stalled_site_fails_without_changing_identity(registry):
    seen = []

    def handler(req: httpx.Request):
        seen.append(req.headers["user-agent"])
        raise httpx.ReadTimeout("stalled", request=req)

    with pytest.raises(h.UpstreamError):
        await client_with(handler).get("https://stall.example/x", "fred")
    assert seen == [h.UA_PROFILES["terminal"]] * 2  # one second chance, same identity
    assert registry.get("fred").to_dict()["health"] == "error"


async def test_identity_remembered_by_an_older_version_is_ignored(registry):
    get_db().kv_set("http_ua", "old.example", "browser")
    seen = []

    def handler(req: httpx.Request):
        seen.append(req.headers["user-agent"])
        return httpx.Response(200)

    await client_with(handler).get("https://old.example/x", "yahoo")
    assert seen == [h.UA_PROFILES["terminal"]]


async def test_caller_imposed_user_agent_is_never_changed(registry):
    seen = []

    def handler(req: httpx.Request):
        seen.append(req.headers["user-agent"])
        return httpx.Response(403)

    with pytest.raises(h.UpstreamError):
        await client_with(handler).get("https://www.sec.gov/x", "sec", retries=0, headers={"User-Agent": "Me me@x.org"})
    assert seen == ["Me me@x.org"]


async def test_yahoo_refusing_quotes_is_reported_and_not_hammered(registry, monkeypatch):
    """Yahoo answers 429 to the session request of unknown software while price history keeps working."""
    from app.api import system
    from app.providers import yahoo

    monkeypatch.setattr(system, "registry", registry)
    session_calls = []
    refused = True

    def handler(req: httpx.Request):
        if req.url.path.endswith("getcrumb"):
            session_calls.append(1)
            return httpx.Response(429) if refused else httpx.Response(200, text="abc")
        if "/chart/" in req.url.path:
            return httpx.Response(200, json={"chart": {"result": [{"meta": {}, "timestamp": []}]}})
        return httpx.Response(404 if req.url.host == "fc.yahoo.com" else 200, json={"quoteResponse": {"result": []}})

    async def no_wait(_):
        pass

    monkeypatch.setattr(h.asyncio, "sleep", no_wait)
    h.set_http(client_with(handler))

    async def yahoo_row():
        return next(r for r in await system.sources() if r["id"] == "yahoo")

    with pytest.raises(h.UpstreamError):
        await yahoo.quotes(["AAPL"])
    first = len(session_calls)
    with pytest.raises(h.UpstreamError):
        await yahoo.quotes(["MSFT"])
    assert len(session_calls) == first  # known refusal: Yahoo is not asked again right away
    await yahoo.chart("AAPL")
    row = await yahoo_row()
    assert row["health"] == "partial" and "refuses" in row["details"][0]
    # Yahoo is asked again later, and everything goes back to normal if it accepts
    refused = False
    yahoo._crumb.refused_at -= yahoo.REFUSAL_PAUSE + 1
    await yahoo.quotes(["AAPL"])
    row = await yahoo_row()
    assert row["health"] == "ok" and not row.get("details")
