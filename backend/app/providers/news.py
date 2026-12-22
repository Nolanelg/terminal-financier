"""News connectors: RSS/Atom feeds (official institutions & publishers) and GDELT DOC 2.0.

Only headline, summary snippet published by the feed itself, date and link are kept.
Articles are never scraped and paywalls are never bypassed: the reader opens the
original publisher page.
"""
from __future__ import annotations

import calendar
import html
import re
from dataclasses import dataclass

import feedparser

from app.core.http import get_http


@dataclass(frozen=True)
class Feed:
    id: str
    name: str
    url: str
    category: str  # markets | central_bank | regulator | macro | crypto
    region: str  # US, EU, FR, UK, GLOBAL
    lang: str = "en"


FEEDS: list[Feed] = [
    Feed("mw_top", "MarketWatch - Top Stories", "https://feeds.content.dowjones.io/public/rss/mw_topstories",
         "markets", "US"),
    Feed("mw_pulse", "MarketWatch - Market Pulse", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse",
         "markets", "US"),
    Feed("cnbc_top", "CNBC - Top News", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "markets", "US"),
    Feed("cnbc_markets", "CNBC - Markets", "https://www.cnbc.com/id/20910258/device/rss/rss.html", "markets", "US"),
    # Les Echos' public RSS endpoint answered HTTP 503 in Nov 2026; Le Monde's economy feed is used for French news.
    Feed("lemonde_eco", "Le Monde - Economie", "https://www.lemonde.fr/economie/rss_full.xml", "markets", "FR", "fr"),
    Feed("fed_press", "Federal Reserve - Press releases", "https://www.federalreserve.gov/feeds/press_all.xml",
         "central_bank", "US"),
    Feed("fed_speeches", "Federal Reserve - Speeches", "https://www.federalreserve.gov/feeds/speeches.xml",
         "central_bank", "US"),
    Feed("ecb_press", "ECB - Press, speeches, interviews", "https://www.ecb.europa.eu/rss/press.html",
         "central_bank", "EU"),
    Feed("ecb_blog", "ECB - Blog", "https://www.ecb.europa.eu/rss/blog.html", "central_bank", "EU"),
    Feed("boe_news", "Bank of England - News", "https://www.bankofengland.co.uk/rss/news", "central_bank", "UK"),
    Feed("boe_speeches", "Bank of England - Speeches", "https://www.bankofengland.co.uk/rss/speeches",
         "central_bank", "UK"),
    Feed("boe_pubs", "Bank of England - Publications", "https://www.bankofengland.co.uk/rss/publications",
         "central_bank", "UK"),
    Feed("sec_press", "SEC - Press releases", "https://www.sec.gov/news/pressreleases.rss", "regulator", "US"),
]
FEEDS_BY_ID = {f.id: f for f in FEEDS}

_TAG = re.compile(r"<[^>]+>")


def clean(text: str | None, limit: int = 400) -> str:
    if not text:
        return ""
    t = html.unescape(_TAG.sub(" ", text))
    t = re.sub(r"\s+", " ", t).strip()
    return t[: limit - 1] + "…" if len(t) > limit else t


def parse_feed(feed: Feed, raw: bytes | str) -> list[dict]:
    parsed = feedparser.parse(raw)
    items = []
    for e in parsed.entries[:60]:
        ts = None
        for k in ("published_parsed", "updated_parsed"):
            if e.get(k):
                ts = calendar.timegm(e[k])
                break
        link = e.get("link")
        title = clean(e.get("title"), 300)
        if not link or not title:
            continue
        items.append({
            "id": link,
            "title": title,
            "summary": clean(e.get("summary") or e.get("description")),
            "url": link,
            "published": ts,
            "source": feed.name,
            "source_id": feed.id,
            "category": feed.category,
            "region": feed.region,
            "lang": feed.lang,
        })
    return items


async def fetch_feed(feed: Feed) -> list[dict]:
    r = await get_http().get(feed.url, "rss", retries=1,
                             headers={"Accept": "application/rss+xml, application/xml, text/xml, */*"})
    return parse_feed(feed, r.content)


async def gdelt_search(query: str, max_records: int = 75, timespan: str = "3d") -> list[dict]:
    r = await get_http().get(
        "https://api.gdeltproject.org/api/v2/doc/doc", "gdelt", retries=0,
        params={"query": query, "mode": "artlist", "format": "json", "maxrecords": max_records,
                "sort": "datedesc", "timespan": timespan},
    )
    try:
        arts = r.json().get("articles", [])
    except ValueError:  # GDELT answers plain text on malformed queries / throttling
        raise RuntimeError(f"GDELT: {r.text[:160]}")
    out = []
    for a in arts:
        sd = a.get("seendate")  # 20261127T101500Z
        ts = None
        if sd:
            from datetime import datetime, timezone

            ts = int(datetime.strptime(sd, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp())
        out.append({
            "id": a.get("url"), "title": clean(a.get("title"), 300), "summary": "", "url": a.get("url"),
            "published": ts, "source": a.get("domain"), "source_id": "gdelt", "category": "markets",
            "region": a.get("sourcecountry") or "GLOBAL", "lang": (a.get("language") or "")[:2].lower(),
        })
    return out
