"""Shared async HTTP client with per-host politeness (concurrency + spacing) and retries.

Every outbound call goes through ``HttpClient.get/post`` so that quotas of the free
tiers are respected centrally (e.g. CoinGecko ~30 calls/min, SEC <= 10 req/s,
GDELT ~1 req/5 s) and failures are recorded in the provider registry.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)


class UpstreamError(RuntimeError):
    def __init__(self, provider: str, message: str, status: int | None = None):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.status = status


class OfflineError(UpstreamError):
    pass


@dataclass
class HostPolicy:
    concurrency: int = 4
    min_interval: float = 0.0  # seconds between two request starts
    _sem: asyncio.Semaphore | None = field(default=None, repr=False)
    _last: float = 0.0
    _lock: asyncio.Lock | None = field(default=None, repr=False)

    def sem(self) -> asyncio.Semaphore:
        if self._sem is None:
            self._sem = asyncio.Semaphore(self.concurrency)
        return self._sem

    def lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock


HOST_POLICIES: dict[str, tuple[int, float]] = {
    "query1.finance.yahoo.com": (6, 0.05),
    "query2.finance.yahoo.com": (6, 0.05),
    "fred.stlouisfed.org": (2, 0.35),
    "api.stlouisfed.org": (2, 0.5),
    "api.coingecko.com": (1, 2.2),
    "www.sec.gov": (2, 0.15),
    "data.sec.gov": (2, 0.15),
    "api.gdeltproject.org": (1, 5.5),
    "ec.europa.eu": (3, 0.1),
    "publicreporting.cftc.gov": (2, 0.2),
    "data-api.ecb.europa.eu": (3, 0.1),
    "www.imf.org": (2, 0.2),
}

DEFAULT_UA = "Mozilla/5.0 (compatible; TerminalFinancier/1.0; personal research)"
LIBRARY_UA = f"python-httpx/{httpx.__version__}"

# Both identifications are honest: our own name, or the HTTP library we really use (some CDNs stall or reject
# the former but accept the latter). One per host, fixed: a site that refuses it is reported as unavailable.
UA_PROFILES: dict[str, str] = {"terminal": DEFAULT_UA, "library": LIBRARY_UA}
HOST_PROFILE = {"fred.stlouisfed.org": "library", "api.stlouisfed.org": "library", "www.imf.org": "library"}


class HttpClient:
    def __init__(self, timeout: float | None = None):
        s = get_settings()
        self._client = httpx.AsyncClient(
            timeout=timeout or s.http_timeout,
            follow_redirects=True,
            headers={"Accept-Encoding": "gzip, deflate"},
        )
        self._policies: dict[str, HostPolicy] = {}
        self.offline = s.offline

    def policy(self, host: str) -> HostPolicy:
        p = self._policies.get(host)
        if p is None:
            c, i = HOST_POLICIES.get(host, (4, 0.0))
            p = self._policies[host] = HostPolicy(concurrency=c, min_interval=i)
        return p

    @property
    def cookies(self) -> httpx.Cookies:
        return self._client.cookies

    async def request(self, method: str, url: str, provider: str, *, retries: int = 2, **kw) -> httpx.Response:
        from app.core.registry import registry

        if self.offline:
            raise OfflineError(provider, "offline mode: network disabled")
        host = urlparse(url).hostname or ""
        headers = dict(kw.pop("headers", None) or {})
        if not any(k.lower() == "user-agent" for k in headers):  # e.g. SEC: identity imposed by the source
            headers["User-Agent"] = UA_PROFILES[HOST_PROFILE.get(host, "terminal")]
        pol = self.policy(host)
        last_exc: Exception | None = None
        for attempt in range(retries + 1):
            async with pol.sem():
                if pol.min_interval:
                    async with pol.lock():
                        wait = pol._last + pol.min_interval - time.monotonic()
                        if wait > 0:
                            await asyncio.sleep(wait)
                        pol._last = time.monotonic()
                t0 = time.monotonic()
                try:
                    resp = await self._client.request(method, url, headers=headers, **kw)
                except httpx.HTTPError as exc:
                    last_exc = UpstreamError(provider, f"network error: {exc.__class__.__name__}: {exc}")
                    registry.record(provider, ok=False, error=str(last_exc), latency=time.monotonic() - t0)
                    if isinstance(exc, httpx.TimeoutException) and attempt >= 1:
                        break  # a site that stalls twice will stall again: fail fast
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
            latency = time.monotonic() - t0
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                registry.record(provider, ok=False, error=f"HTTP {resp.status_code}", latency=latency)
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            if resp.status_code >= 400:
                err = UpstreamError(provider, f"HTTP {resp.status_code} for {host}", resp.status_code)
                registry.record(provider, ok=False, error=str(err), latency=latency)
                raise err
            registry.record(provider, ok=True, latency=latency)
            return resp
        assert last_exc is not None
        raise last_exc

    async def get(self, url: str, provider: str, **kw) -> httpx.Response:
        return await self.request("GET", url, provider, **kw)

    async def post(self, url: str, provider: str, **kw) -> httpx.Response:
        return await self.request("POST", url, provider, **kw)

    async def aclose(self) -> None:
        await self._client.aclose()


_client: HttpClient | None = None


def get_http() -> HttpClient:
    global _client
    if _client is None:
        _client = HttpClient()
    return _client


def set_http(client: HttpClient | None) -> None:
    global _client
    _client = client
