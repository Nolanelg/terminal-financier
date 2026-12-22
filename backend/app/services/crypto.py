"""Crypto markets: CoinGecko market data, global stats/dominance, Fear & Greed sentiment."""
from __future__ import annotations

from app.analytics import perf
from app.core.provenance import Provenance, Timeliness, envelope
from app.providers import crypto as cp
from app.services.base import apply_meta, cached, ts_to_dt

CG = dict(source="CoinGecko", source_id="coingecko", source_url="https://www.coingecko.com")


async def markets(vs: str = "usd", per_page: int = 100) -> dict:
    rows, meta = await cached(f"cg:markets:{vs}:{per_page}", 120, lambda: cp.cg_markets(vs, per_page))
    p = Provenance(**CG, timeliness=Timeliness.DELAYED, currency=vs.upper(),
                   note="Aggregated volume-weighted prices across exchanges (market data). Refreshed every ~2 min. "
                        "Data provided by CoinGecko.")
    if rows:
        from datetime import datetime

        lu = [r["last_updated"] for r in rows if r.get("last_updated")]
        if lu:
            p.as_of = datetime.fromisoformat(max(lu).replace("Z", "+00:00"))
    return envelope(rows, apply_meta(p, meta))


async def global_stats() -> dict:
    g, meta = await cached("cg:global", 300, cp.cg_global)
    p = Provenance(**CG, timeliness=Timeliness.DELAYED, as_of=ts_to_dt(g.get("updated_at")), currency="USD",
                   note="Dominance = coin market cap / total crypto market cap (CoinGecko estimate).")
    return envelope(g, apply_meta(p, meta))


async def chart(coin_id: str, days: str = "365", vs: str = "usd") -> dict:
    d, meta = await cached(f"cg:chart:{coin_id}:{vs}:{days}", 900, lambda: cp.cg_chart(coin_id, vs, days))
    prices = [p for _, p in d["prices"]]
    stats = {
        "vol_annualized": perf.annualized_vol(prices, 365) if len(prices) > 30 else None,
        "max_drawdown": perf.max_drawdown(prices)["max_drawdown"] if prices else None,
    }
    p = Provenance(**CG, timeliness=Timeliness.EOD if days not in ("1", "7") else Timeliness.DELAYED,
                   currency=vs.upper(), note="Crypto trades 24/7: volatility annualised with 365 periods.")
    return envelope({**d, "stats": stats}, apply_meta(p, meta))


async def sentiment() -> dict:
    d, meta = await cached("fng", 3600, lambda: cp.fear_greed(365))
    p = Provenance(source="Alternative.me Crypto Fear & Greed Index", source_id="alternative_me",
                   source_url="https://alternative.me/crypto/fear-and-greed-index/", timeliness=Timeliness.EOD,
                   frequency="D", as_of=ts_to_dt(d[0]["t"]) if d else None,
                   note="ESTIMATE / composite sentiment indicator (volatility, momentum, social, dominance, trends). "
                        "Not market data.")
    return envelope(d, apply_meta(p, meta))
