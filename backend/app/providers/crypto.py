"""Crypto connectors: CoinGecko (market data) and Alternative.me (Fear & Greed sentiment)."""
from __future__ import annotations

from app.core.http import UpstreamError, get_http

CG = "https://api.coingecko.com/api/v3"


async def cg_markets(vs: str = "usd", per_page: int = 100, page: int = 1, ids: str | None = None) -> list[dict]:
    params = {"vs_currency": vs, "order": "market_cap_desc", "per_page": per_page, "page": page,
              "sparkline": "true", "price_change_percentage": "1h,24h,7d,30d,1y"}
    if ids:
        params["ids"] = ids
    r = await get_http().get(f"{CG}/coins/markets", "coingecko", params=params)
    out = []
    for c in r.json():
        out.append({
            "id": c["id"], "symbol": (c.get("symbol") or "").upper(), "name": c.get("name"),
            "image": c.get("image"), "rank": c.get("market_cap_rank"), "price": c.get("current_price"),
            "market_cap": c.get("market_cap"), "fdv": c.get("fully_diluted_valuation"),
            "volume_24h": c.get("total_volume"), "high_24h": c.get("high_24h"), "low_24h": c.get("low_24h"),
            "chg_1h": c.get("price_change_percentage_1h_in_currency"),
            "chg_24h": c.get("price_change_percentage_24h_in_currency"),
            "chg_7d": c.get("price_change_percentage_7d_in_currency"),
            "chg_30d": c.get("price_change_percentage_30d_in_currency"),
            "chg_1y": c.get("price_change_percentage_1y_in_currency"),
            "circulating_supply": c.get("circulating_supply"), "total_supply": c.get("total_supply"),
            "max_supply": c.get("max_supply"), "ath": c.get("ath"), "ath_change_pct": c.get("ath_change_percentage"),
            "ath_date": c.get("ath_date"), "last_updated": c.get("last_updated"),
            "sparkline": ((c.get("sparkline_in_7d") or {}).get("price") or [])[::4],
        })
    return out


async def cg_global() -> dict:
    r = await get_http().get(f"{CG}/global", "coingecko")
    d = r.json().get("data") or {}
    if not d:
        raise UpstreamError("coingecko", "empty /global")
    return {
        "total_market_cap_usd": d.get("total_market_cap", {}).get("usd"),
        "total_volume_usd": d.get("total_volume", {}).get("usd"),
        "dominance": d.get("market_cap_percentage", {}),
        "mcap_change_24h_pct": d.get("market_cap_change_percentage_24h_usd"),
        "active_cryptocurrencies": d.get("active_cryptocurrencies"),
        "markets": d.get("markets"),
        "updated_at": d.get("updated_at"),
    }


async def cg_chart(coin_id: str, vs: str = "usd", days: str = "365") -> dict:
    r = await get_http().get(f"{CG}/coins/{coin_id}/market_chart", "coingecko",
                             params={"vs_currency": vs, "days": days})
    d = r.json()
    return {
        "prices": [[int(t / 1000), p] for t, p in d.get("prices", [])],
        "market_caps": [[int(t / 1000), p] for t, p in d.get("market_caps", [])],
        "volumes": [[int(t / 1000), p] for t, p in d.get("total_volumes", [])],
    }


async def fear_greed(limit: int = 90) -> list[dict]:
    r = await get_http().get("https://api.alternative.me/fng/", "alternative_me", params={"limit": limit})
    return [
        {"t": int(x["timestamp"]), "value": int(x["value"]), "label": x["value_classification"]}
        for x in r.json().get("data", [])
    ]
