"""News aggregation: RSS feeds + Yahoo company headlines + GDELT, de-duplicated and auto-tagged.

Tags (asset class / country / sector) come from transparent keyword rules and are
labelled "auto-tagged" in the UI - they are an aid to filtering, not editorial judgement.
"""
from __future__ import annotations

import asyncio
import re
import time

from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import news as np
from app.services.base import cached

ASSET_RULES = {
    "equities": r"\b(stocks?|shares|equit(y|ies)|s&p|nasdaq|dow|earnings|ipo|cac 40|dax|ftse|nikkei|bourse|actions?)\b",
    "rates": r"\b(bonds?|treasur(y|ies)|yields?|gilts?|bunds?|oat|rate (cut|hike)s?|(cuts?|hikes?|raises?|lowers?|holds?)"
             r" (interest )?rates?|interest rates?|taux|obligat)",
    "fx": r"\b(dollar|euro(?![- ]?(area|zone))|yen|sterling|pound|currenc(y|ies)|forex|fx|yuan|franc)\b",
    "commodities": r"\b(oil|crude|brent|wti|gold|silver|copper|natural gas|opec|commodit(y|ies)|wheat|p[ée]trole|lingots?|(l|once d)['’]or)\b",
    "crypto": r"\b(bitcoin|ethereum|crypto|blockchain|stablecoin|btc|eth)\b",
    "macro": r"\b(inflation|gdp|jobs|payrolls|unemployment|cpi|pmi|recession|growth|tariffs?|trade (truce|war|deal|talks)|economy|pib|ch[ôo]mage)\b",
    "central_banks": r"\b(fed|federal reserve|fomc|ecb|bce|bank of england|boe|boj|bank of japan|pboc|powell|lagarde"
                     r"|central bank|monetary policy)\b",
}
COUNTRY_RULES = {
    "US": r"\b(u\.s\.|us|united states|america|wall street|fed|washington|trump)\b",
    "EU": r"\b(europe|european|eurozone|euro area|ecb|eu|brussels|zone euro)\b",
    "FR": r"\b(france|french|paris|cac 40|macron|fran[çc]ais)\b",
    "DE": r"\b(germany|german|berlin|dax|bundesbank|allemagne)\b",
    "UK": r"\b(uk|britain|british|london|ftse|bank of england|sterling|royaume-uni)\b",
    "JP": r"\b(japan|japanese|tokyo|nikkei|yen|boj|japon)\b",
    "CN": r"\b(china|chinese|beijing|yuan|pboc|hong kong|chine)\b",
}
SECTOR_RULES = {
    "Technology": r"\b(tech|software|chips?|semiconductors?|ai|artificial intelligence|nvidia|apple|microsoft|cloud)\b",
    "Financials": r"\b(banks?|banking|lenders?|insurers?|jpmorgan|goldman|bnp|hsbc|asset managers?)\b",
    "Energy": r"\b(oil|gas|energy|exxon|chevron|totalenergies|shell|bp|renewables?)\b",
    "Health Care": r"\b(pharma|drugs?|biotech|health|fda|vaccines?|pfizer|lilly|novo)\b",
    "Consumer": r"\b(retail(ers)?|consumers?|luxury|lvmh|walmart|amazon|spending)\b",
    "Industrials": r"\b(airlines?|aerospace|boeing|airbus|defen[cs]e|manufactur\w*|industrial)\b",
    "Autos": r"\b(automakers?|cars?|tesla|ev|electric vehicles?|stellantis|volkswagen|renault)\b",
    "Real Estate": r"\b(real estate|housing|mortgages?|property|reits?|immobilier)\b",
}
_compiled = {
    "asset": {k: re.compile(v, re.I) for k, v in ASSET_RULES.items()},
    "country": {k: re.compile(v, re.I) for k, v in COUNTRY_RULES.items()},
    "sector": {k: re.compile(v, re.I) for k, v in SECTOR_RULES.items()},
}


def tag(item: dict) -> dict:
    text = f"{item.get('title', '')} {item.get('summary', '')}"
    item["assets"] = [k for k, rx in _compiled["asset"].items() if rx.search(text)]
    if item.get("category") == "central_bank" and "central_banks" not in item["assets"]:
        item["assets"].append("central_banks")
    item["countries"] = [k for k, rx in _compiled["country"].items() if rx.search(text)]
    if item.get("region") in COUNTRY_RULES and item["region"] not in item["countries"]:
        item["countries"].append(item["region"])
    if item.get("region") == "EU" and "EU" not in item["countries"]:
        item["countries"].append("EU")
    item["sectors"] = [k for k, rx in _compiled["sector"].items() if rx.search(text)]
    return item


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()[:90]


def dedupe(items: list[dict]) -> list[dict]:
    """Drop duplicates by URL (sans query string) and by normalised title; keep the earliest-seen copy,
    recording the other sources in ``also``."""
    seen_url: dict[str, dict] = {}
    seen_title: dict[str, dict] = {}
    out = []
    for it in sorted(items, key=lambda x: -(x.get("published") or 0)):
        url = (it.get("url") or "").split("?")[0].rstrip("/")
        nt = norm_title(it.get("title", ""))
        dup = seen_url.get(url) or (seen_title.get(nt) if len(nt) > 25 else None)
        if dup:
            if it.get("source") and it["source"] != dup.get("source"):
                dup.setdefault("also", []).append(it["source"])
            continue
        seen_url[url] = it
        seen_title[nt] = it
        out.append(it)
    return out


async def _feed(feed: np.Feed) -> list[dict]:
    items, _ = await cached(f"rss:{feed.id}", 300, lambda: np.fetch_feed(feed))
    return items


async def all_feeds(feed_ids: list[str] | None = None) -> tuple[list[dict], dict[str, str]]:
    feeds = [f for f in np.FEEDS if not feed_ids or f.id in feed_ids]
    res = await asyncio.gather(*(_feed(f) for f in feeds), return_exceptions=True)
    items, errors = [], {}
    for f, r in zip(feeds, res):
        if isinstance(r, BaseException):
            errors[f.id] = str(r)[:160]
            FEED_STATUS[f.id] = {"name": f.name, "url": f.url, "ok": False, "error": errors[f.id]}
        else:
            items.extend(r)
            FEED_STATUS[f.id] = {"name": f.name, "url": f.url, "ok": True, "error": None}
    return items, errors


# Last known status of every RSS feed (exposed in /api/sources so a failing feed is identifiable).
FEED_STATUS: dict[str, dict] = {}


def apply_filters(items: list[dict], q: str | None = None, asset: str | None = None, country: str | None = None,
                  sector: str | None = None, source: str | None = None, category: str | None = None,
                  since: int | None = None) -> list[dict]:
    out = []
    rx = re.compile(re.escape(q), re.I) if q else None
    for it in items:
        if rx and not rx.search(f"{it.get('title', '')} {it.get('summary', '')} {it.get('source', '')}"):
            continue
        if asset and asset not in it.get("assets", []):
            continue
        if country and country not in it.get("countries", []):
            continue
        if sector and sector not in it.get("sectors", []):
            continue
        if source and it.get("source_id") != source:
            continue
        if category and it.get("category") != category:
            continue
        if since and (it.get("published") or 0) < since:
            continue
        out.append(it)
    return out


async def feed(q: str | None = None, asset: str | None = None, country: str | None = None,
               sector: str | None = None, source: str | None = None, category: str | None = None,
               symbol: str | None = None, hours: int = 72, limit: int = 200, gdelt: bool = False) -> dict:
    items, errors = await all_feeds()
    if symbol:
        try:
            from app.services.equity import news_for

            items += (await news_for(symbol))["data"]
        except Exception as exc:
            errors["yahoo"] = str(exc)[:160]
    gitems: list[dict] = []
    if q and len(q) >= 2:  # publisher headlines matching the keyword (Yahoo Finance news search)
        try:
            from app.providers import yahoo

            ys, _ = await cached(f"ynewsq:{q.lower()}", 600, lambda: yahoo.search(q, 0, 25))
            gitems += [{**n, "summary": "", "source": n["publisher"], "source_id": "yahoo_search",
                        "category": "markets", "region": None} for n in ys["news"]]
        except Exception as exc:
            errors["yahoo_search"] = str(exc)[:160]
    if gdelt and q:
        try:
            gq = f'"{q}" sourcelang:english' if " " in q else f"{q} sourcelang:english"
            g, _ = await cached(f"gdelt:{q.lower()}", 900, lambda: np.gdelt_search(gq))
            gitems += g
        except Exception as exc:
            errors["gdelt"] = str(exc)[:160]
    items = dedupe([tag(dict(i)) for i in items] + [tag(dict(i)) for i in gitems])
    since = int(time.time()) - hours * 3600 if hours else None
    if symbol and not q:
        rows = [i for i in items if i.get("source_id") == "yahoo" or symbol.upper() in (i.get("tickers") or [])
                or re.search(rf"\b{re.escape(symbol.split('.')[0])}\b", i.get("title", ""), re.I)]
    else:
        # keyword-search results (GDELT, Yahoo) already matched at source: don't re-filter them on the title
        matched = ("gdelt", "yahoo_search")
        rows = [i for i in items if i.get("source_id") in matched]
        rows = apply_filters(rows, None, None, country, sector, source, category, since) + apply_filters(
            [i for i in items if i.get("source_id") not in matched], q, asset, country, sector, source, category,
            since)
        rows.sort(key=lambda x: -(x.get("published") or 0))
    rows = rows[:limit]
    p = Provenance(source="RSS feeds (official & publishers), Yahoo Finance, GDELT", source_id="rss",
                   timeliness=Timeliness.DELAYED,
                   note="Headlines, publisher snippets and links only - full articles open on the publisher site "
                        "(paywalls respected). Tags are keyword-based (auto-tagged).",
                   status=Status.PARTIAL if errors else Status.OK)
    return envelope({"items": rows, "sources": [{"id": f.id, "name": f.name, "category": f.category,
                                                 "region": f.region, "error": errors.get(f.id)} for f in np.FEEDS],
                     "count": len(rows)}, p, [f"{k}: {v}" for k, v in errors.items()])
