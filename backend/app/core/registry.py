"""Provider registry: static description of each data source + live health statistics.

Exposed at ``GET /api/sources`` and rendered by the SRC (data sources) panel.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from app.config import get_settings


@dataclass
class ProviderInfo:
    id: str
    name: str
    category: str
    url: str
    key_env: str | None = None  # env var holding an optional key
    key_required: bool = False
    timeliness: str = "delayed"
    coverage: str = ""
    limits: str = ""
    terms: str = ""
    # live stats
    calls: int = 0
    failures: int = 0
    last_ok: str | None = None
    last_error: str | None = None
    last_error_at: str | None = None
    avg_latency_ms: float | None = None
    _lat_sum: float = field(default=0.0, repr=False)

    def configured(self) -> bool:
        if not self.key_env:
            return True
        return bool(getattr(get_settings(), self.key_env.lower().removeprefix("tf_"), None))

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("_lat_sum", None)
        d["configured"] = self.configured()
        if self.key_required and not d["configured"]:
            d["health"] = "not_configured"
        elif self.calls == 0:
            d["health"] = "idle"
        elif self.last_error_at and (not self.last_ok or self.last_error_at > self.last_ok):
            # HTTP 429 = the free tier's rate limit: the source works, it just asks us to slow down
            # HTTP 403 = the site refuses access: we do not insist
            err = self.last_error or ""
            d["health"] = "limited" if "429" in err else "unavailable" if "HTTP 403" in err else "error"
        else:
            d["health"] = "ok"
        return d


PROVIDERS: list[ProviderInfo] = [
    ProviderInfo("yahoo", "Yahoo Finance (unofficial endpoints)", "market",
                 "https://finance.yahoo.com", timeliness="delayed",
                 coverage="Global equities, indices, ETFs, FX, futures, crypto; fundamentals; screener; calendars",
                 limits="Undocumented, rate-limited per IP; cookie+crumb required for quote/summary endpoints",
                 terms="Personal, non-commercial use only. Quotes delayed per exchange rules (typ. 15-20 min, "
                       "some US quotes real-time)."),
    ProviderInfo("fred", "FRED - Federal Reserve Bank of St. Louis", "macro",
                 "https://fred.stlouisfed.org", key_env="TF_FRED_API_KEY", key_required=False,
                 timeliness="historical",
                 coverage="800k+ US & international series (rates, inflation, labour, money, OECD mirrors)",
                 limits="Keyless CSV download used by default; optional API key enables metadata",
                 terms="Free; cite the original source of each series"),
    ProviderInfo("ecb", "ECB Data Portal (SDMX)", "macro", "https://data.ecb.europa.eu",
                 timeliness="historical", coverage="Euro-area rates, yield curves, FX reference rates, money, balance sheet",
                 limits="No key, no published quota", terms="Free reuse with attribution"),
    ProviderInfo("eurostat", "Eurostat dissemination API", "macro", "https://ec.europa.eu/eurostat",
                 timeliness="historical", coverage="EU / euro-area / member-state macro statistics",
                 limits="No key", terms="Free reuse with attribution (Commission Decision 2011/833/EU)"),
    ProviderInfo("imf", "IMF DataMapper (WEO)", "macro", "https://www.imf.org/external/datamapper",
                 timeliness="historical", coverage="Annual macro for ~190 countries incl. IMF projections",
                 limits="No key", terms="Free with attribution; projections are IMF staff estimates"),
    ProviderInfo("worldbank", "World Bank Indicators API (fallback)", "macro", "https://data.worldbank.org",
                 timeliness="historical", coverage="Annual indicators; used only when the IMF DataMapper is unreachable",
                 limits="No key", terms="CC BY 4.0"),
    ProviderInfo("treasury", "US Treasury - Daily Par Yield Curve", "rates",
                 "https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics",
                 timeliness="eod", coverage="US Treasury par yield curve 1M-30Y, daily", limits="No key",
                 terms="Public domain (US Government)"),
    ProviderInfo("boe", "Bank of England Database (IADB)", "rates",
                 "https://www.bankofengland.co.uk/boeapps/database", timeliness="eod",
                 coverage="Bank Rate, gilt yields, SONIA", limits="No key", terms="Open Government Licence"),
    ProviderInfo("sec", "SEC EDGAR (submissions & XBRL company facts)", "fundamentals",
                 "https://www.sec.gov/edgar", key_env="TF_SEC_USER_AGENT", key_required=True,
                 timeliness="historical",
                 coverage="US-listed issuers: filings, as-reported XBRL financial facts",
                 limits="<= 10 requests/s; descriptive User-Agent with contact required (TF_SEC_USER_AGENT)",
                 terms="Public data"),
    ProviderInfo("cftc", "CFTC Commitments of Traders", "futures positioning", "https://publicreporting.cftc.gov",
                 timeliness="historical", coverage="Futures positions of large traders by category",
                 limits="No key, no published quota (read at most every 30 min)",
                 terms="US government data in the public domain; CFTC acknowledgement requested"),
    ProviderInfo("coingecko", "CoinGecko public API", "crypto", "https://www.coingecko.com/en/api",
                 timeliness="delayed", coverage="Crypto prices, market caps, volumes, dominance",
                 limits="Keyless public tier ~5-30 calls/min (enforced client-side)",
                 terms="Attribution required ('Data provided by CoinGecko')"),
    ProviderInfo("alternative_me", "Alternative.me Crypto Fear & Greed", "crypto", "https://alternative.me/crypto/",
                 timeliness="eod", coverage="Daily sentiment index (0-100)", limits="No key",
                 terms="Free with attribution; composite estimate, not market data"),
    ProviderInfo("gdelt", "GDELT DOC 2.0", "news", "https://www.gdeltproject.org",
                 timeliness="delayed", coverage="Global news metadata (title, url, domain, country)",
                 limits="~1 request / 5 s", terms="Free and open; links only, no article text"),
    ProviderInfo("rss", "Official & publisher RSS feeds", "news", "",
                 timeliness="delayed", coverage="Fed, ECB, BoE, SEC, MarketWatch, CNBC, Le Monde...",
                 limits="Polled every few minutes", terms="Headlines + links only; full text stays on publisher site"),
    ProviderInfo("cb_sites", "Central bank websites (FOMC & ECB meeting calendars)", "central_banks",
                 "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", timeliness="reference",
                 coverage="FOMC and ECB Governing Council meeting schedules", limits="Official HTML pages parsed daily", terms="Public information"),
    ProviderInfo("curated", "Curated reference data (in repository)", "reference", "",
                 timeliness="reference",
                 coverage="Static instrument metadata (contract specs, ETF identifiers) with source links",
                 limits="Manually maintained - verify against issuer documents", terms=""),
]


class Registry:
    def __init__(self, providers: list[ProviderInfo]):
        self._p = {p.id: p for p in providers}

    def get(self, pid: str) -> ProviderInfo:
        return self._p[pid]

    def record(self, pid: str, ok: bool, error: str | None = None, latency: float | None = None) -> None:
        p = self._p.get(pid)
        if p is None:
            return
        now = datetime.now(timezone.utc).isoformat()
        p.calls += 1
        if latency is not None:
            p._lat_sum += latency
            p.avg_latency_ms = round(p._lat_sum / p.calls * 1000, 1)
        if ok:
            p.last_ok = now
        else:
            p.failures += 1
            p.last_error = (error or "error")[:300]
            p.last_error_at = now

    def all(self) -> list[dict]:
        return [p.to_dict() for p in self._p.values()]


registry = Registry(PROVIDERS)
