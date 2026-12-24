"""Pure rules behind the ten-second briefing (no I/O; unit-tested): market session, breadth, headline, and which
economic events and news items are worth a line. Rules are explicit so that a choice can always be explained."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

LIVE_MAX_AGE = 60 * 60  # the free quotes are up to 20 min late: a trade from the last hour means an open market


def is_live(market_time: float | None, now: datetime) -> bool:
    """Based on the last trade: the vendor's own "market state" can say CLOSED while an index is moving."""
    return market_time is not None and now.timestamp() - market_time <= LIVE_MAX_AGE


def breadth_by_region(rows: list[dict], now: datetime) -> list[dict]:
    """Up / total per region, telling open markets from those whose last session is over."""
    out: dict[str, dict] = {}
    for r in rows:
        if r.get("change_pct") is None:
            continue
        g = out.setdefault(r["region"], {"region": r["region"], "up": 0, "total": 0, "live": 0, "last_close": None})
        g["total"] += 1
        g["up"] += r["change_pct"] > 0
        if is_live(r.get("market_time"), now):
            g["live"] += 1
        elif r.get("market_time"):
            g["last_close"] = max(g["last_close"] or 0, r["market_time"])
    return list(out.values())


def headline(up: int, total: int, vix: float | None) -> dict | None:
    if not total:
        return None
    share = up / total
    tone, title = (("up", "Markets broadly higher") if share >= 0.7 else
                   ("down", "Markets broadly lower") if share <= 0.3 else ("mixed", "Mixed markets"))
    detail = f"{up} of {total} indices up in their latest session"
    if vix is not None:
        mood = "calm" if vix < 20 else "elevated" if vix < 30 else "very high"
        detail += f" · {mood} volatility (VIX {vix:.1f})"
    return {"tone": tone, "title": title, "detail": detail}


# (family, importance, pattern) - first match wins; labels are those of Yahoo's economic calendar
EVENT_RULES = [(f, w, re.compile(p, re.I)) for f, w, p in (
    ("skip", 0, r"deflator|cons spending|pvt consmp|external demand|cap ex|workweek|index, n?sa|cleveland|dallas"),
    ("rates", 4, r"fomc|fed funds|refinancing rate|deposit rate|bank rate|governing council|boj.*rate|loan prime"),
    ("jobs", 3, r"non-?farm payrolls"),
    ("inflation", 3, r"^(core )?(cpi|hicp|pce price)\b.*\b(yy|flash|tokyo|nationwide)|^core pce"),
    ("inflation", 2, r"\b(cpi|hicp|pce)\b"),
    ("growth", 2.5, r"\bgdp\b"),
    ("pmi", 2, r"ism (manufacturing|n-mfg) pmi|nbs manufacturing pmi|tankan big mf idx"),
    ("unemployment", 2, r"unemployment rate"),
    ("retail", 1.5, r"^retail sales (mm|yy)"),
    ("producer prices", 1.5, r"ppi final demand yy"),
    ("claims", 1, r"initial jobless|jobless clm(?! 4wk)"),
    ("sentiment", 1, r"zew economic|u mich sentiment|^consumer confidence$|economic sentiment"),
    ("activity", 1, r"^durable goods$|industrial (production|output) mm"),
)]
EVENT_COUNTRIES = {"US": 2.0, "EU": 1.5, "EA": 1.5, "EZ": 1.5, "DE": 0.7, "GB": 0.7, "JP": 0.7, "CN": 0.7, "FR": 0.7}
MEGA_CAP = 200e9


def event_score(e: dict) -> tuple[float, str]:
    """(importance, family); 0 = not worth a line in the briefing."""
    if e.get("own"):
        return 3.5, f"own:{e.get('symbol')}"
    if e["type"] == "central_bank":
        return 6.0, "rates"
    if e["type"] == "earnings":
        return (3.0, f"earnings:{e.get('symbol')}") if (e.get("market_cap") or 0) >= MEGA_CAP else (0, "")
    country = EVENT_COUNTRIES.get(e.get("country") or "")
    if country is None:
        return 0, ""
    for family, weight, rx in EVENT_RULES:
        if rx.search(e.get("title") or ""):
            return (weight + country if weight else 0), family
    return 0, ""


def pick_events(events: list[dict], now: datetime, n: int = 3) -> list[dict]:
    """The n most important events still to come: next 24 hours first, then the rest of the list."""
    best: dict[tuple, tuple[float, datetime, dict]] = {}
    for e in events:
        t = datetime.fromisoformat(e["time"].replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        if (t.date() < now.date()) if e.get("all_day") else (t <= now):
            continue
        score, family = event_score(e)
        key = (e.get("country"), family, t.date())  # CPI m/m and y/y of the same release: one line
        if score and (key not in best or score > best[key][0]):
            best[key] = (score, t, e)
    rows = sorted(best.values(), key=lambda x: -x[0])
    soon = [r for r in rows if r[1] <= now + timedelta(hours=24)]
    picked = (soon + [r for r in rows if r not in soon])[:n]
    return [e for _, _, e in sorted(picked, key=lambda x: x[1])]


ADVICE_COLUMN = re.compile(r"\b(I|I[’']m|my|we[’']re retired|should (you|we))\b")


def news_score(item: dict, now: datetime) -> float:
    """0 = not market news. More asset classes concerned and more publishers = higher; older = lower."""
    if not item.get("assets") or item.get("category") == "regulator" or not item.get("published"):
        return 0
    age_h = max(0.0, (now.timestamp() - item["published"]) / 3600)
    macro = bool({"macro", "central_banks", "rates"} & set(item["assets"]))
    score = 3 + min(3, len(item["assets"])) + macro + 1.5 * len(set(item.get("also") or [])) - age_h / 6
    if ADVICE_COLUMN.search(item.get("title") or ""):
        score -= 4
    return max(0.0, score)


def pick_news(items: list[dict], now: datetime, n: int = 3) -> list[dict]:
    out: list[dict] = []
    for score, it in sorted(((news_score(i, now), i) for i in items), key=lambda x: -x[0]):
        if score > 0 and sum(o["source"] == it["source"] for o in out) < 2:
            out.append(it)
        if len(out) == n:
            break
    return out
