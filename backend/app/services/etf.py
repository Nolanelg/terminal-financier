"""ETF & funds: live fund profile (fees, AUM, holdings, sector weights) + curated identifiers."""
from __future__ import annotations

import asyncio

from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import yahoo
from app.providers.yahoo import _num
from app.services import instruments as ins
from app.services.base import apply_meta, cached

REF = {r[0]: dict(zip(("symbol", "name", "issuer", "benchmark", "isin", "replication", "distribution", "domicile",
                       "url"), r)) for r in ins.ETF_REFERENCE}

SECTOR_LABELS = {
    "realestate": "Real Estate", "consumer_cyclical": "Consumer Cyclical", "basic_materials": "Basic Materials",
    "consumer_defensive": "Consumer Defensive", "technology": "Technology",
    "communication_services": "Communication Services", "financial_services": "Financial Services",
    "utilities": "Utilities", "industrials": "Industrials", "energy": "Energy", "healthcare": "Healthcare",
}


def parse_fund(symbol: str, s: dict) -> dict:
    th = s.get("topHoldings") or {}
    fp = s.get("fundProfile") or {}
    pr = s.get("price") or {}
    sd = s.get("summaryDetail") or {}
    ks = s.get("defaultKeyStatistics") or {}
    fperf = s.get("fundPerformance") or {}
    fees = fp.get("feesExpensesInvestment") or {}
    sectors = []
    for d in th.get("sectorWeightings") or []:
        for k, v in d.items():
            w = _num(v)
            if w is not None:
                sectors.append({"sector": SECTOR_LABELS.get(k, k), "weight": w * 100})
    holdings = [
        {"symbol": h.get("symbol"), "name": h.get("holdingName"), "weight": (_num(h.get("holdingPercent")) or 0) * 100}
        for h in th.get("holdings") or []
    ]
    alloc = {k: (_num(th.get(k)) or 0) * 100 for k in ("stockPosition", "bondPosition", "cashPosition",
                                                         "otherPosition", "preferredPosition", "convertiblePosition")
             if _num(th.get(k)) is not None}
    ter = _num(fees.get("annualReportExpenseRatio")) or _num(sd.get("expenseRatio")) or _num(
        ks.get("annualReportExpenseRatio"))
    trailing = {}
    for r in ((fperf.get("trailingReturns") or {}),):
        for k in ("ytd", "oneMonth", "threeMonth", "oneYear", "threeYear", "fiveYear", "tenYear"):
            v = _num(r.get(k))
            if v is not None:
                trailing[k] = v * 100
    if trailing and all(v == 0 for v in trailing.values()):
        trailing = {}  # Yahoo reports 0.0 instead of "missing" for many UCITS funds: never show fake zeros
    annual = [{"year": y.get("year"), "return": (_num(y.get("annualValue")) or 0) * 100}
              for y in (((fperf.get("annualTotalReturns") or {}).get("returns")) or []) if _num(y.get("annualValue"))
              is not None][:10]
    ref = REF.get(symbol, {})
    return {
        "symbol": symbol,
        "name": pr.get("longName") or pr.get("shortName") or ref.get("name"),
        "currency": pr.get("currency"),
        "exchange": pr.get("exchangeName"),
        "price": _num(pr.get("regularMarketPrice")),
        "change_pct": (_num(pr.get("regularMarketChangePercent")) or 0) * 100 if _num(
            pr.get("regularMarketChangePercent")) is not None else None,
        "family": fp.get("family"),
        "category": fp.get("categoryName"),
        "legal_type": fp.get("legalType"),
        "ter_pct": ter * 100 if ter is not None else None,
        "turnover_pct": (_num(fees.get("annualHoldingsTurnover")) or 0) * 100 if _num(
            fees.get("annualHoldingsTurnover")) is not None else None,
        "total_assets": _num(sd.get("totalAssets")) or _num(ks.get("totalAssets")),
        "nav": _num(sd.get("navPrice")),
        "yield_pct": (_num(sd.get("yield")) or 0) * 100 if _num(sd.get("yield")) is not None else None,
        "inception": ks.get("fundInceptionDate"),
        "holdings": holdings,
        "sectors": sorted(sectors, key=lambda x: -x["weight"]),
        "asset_allocation": alloc,
        "equity_stats": {k: _num((th.get("equityHoldings") or {}).get(k)) for k in
                         ("priceToEarnings", "priceToBook", "priceToSales", "priceToCashflow")},
        "bond_stats": {k: _num((th.get("bondHoldings") or {}).get(k)) for k in ("duration", "maturity",
                                                                               "creditQuality")},
        "trailing_returns": trailing,
        "annual_returns": annual,
        "reference": ref or None,
        "geography": None,  # no free machine-readable source - see note
    }


async def fund(symbol: str) -> dict:
    modules = ["topHoldings", "fundProfile", "price", "summaryDetail", "defaultKeyStatistics", "fundPerformance"]
    s, meta = await cached(f"yetf:{symbol}", 6 * 3600, lambda: yahoo.quote_summary(symbol, modules))
    data = parse_fund(symbol, s)
    try:
        from app.analytics import perf
        from app.services.market import get_history

        h, _ = await get_history(symbol, "10y", "1d")
        bars = h["bars"]
        data["price_performance"] = perf.period_returns(bars, h.get("price"))
        data["volatility_1y"] = perf.annualized_vol([b["c"] for b in bars[-253:]])
        data["max_drawdown_10y"] = perf.max_drawdown([b["c"] for b in bars])["max_drawdown"]
        data["history_start"] = bars[0]["t"] if bars else None
    except Exception:
        data["price_performance"] = {}
    p = Provenance(source="Yahoo Finance (fund data by Morningstar)", source_id="yahoo",
                   source_url=f"https://finance.yahoo.com/quote/{symbol}/holdings", timeliness=Timeliness.HISTORICAL,
                   currency=data["currency"],
                   note="Holdings / sector weights as of the vendor's last portfolio update (top 10 only). "
                        "Geographic breakdown is not available from a free machine-readable source: consult the "
                        "issuer factsheet. 'reference' fields are curated from issuer documents (link provided). "
                        "price_performance = price return in trading currency computed by the terminal "
                        "(excludes distributions for distributing funds).")
    if not data["holdings"] and not data["sectors"]:
        p.status = Status.PARTIAL
    return envelope(data, apply_meta(p, meta))


async def universe() -> dict:
    from app.services.market import build_rows

    items = [(s, {"name": r["name"], "issuer": r["issuer"], "benchmark": r["benchmark"], "isin": r["isin"],
                  "replication": r["replication"], "distribution": r["distribution"], "domicile": r["domicile"]})
             for s, r in sorted(REF.items(), key=lambda kv: (kv[1]["benchmark"], kv[0]))]
    rows, errors, qmeta = await build_rows(items)
    from app.services.market import _prov

    return envelope(rows, _prov(rows, qmeta, "ETF market prices (delayed). Identifiers/structure curated from "
                                             "issuer documents; verify against the KID before investing."), errors)


async def compare(symbols: list[str]) -> dict:
    res = await asyncio.gather(*(fund(s) for s in symbols), return_exceptions=True)
    out, errors = [], []
    for s, r in zip(symbols, res):
        if isinstance(r, BaseException):
            errors.append(f"{s}: {r}")
        else:
            out.append(r["data"])
    return envelope(out, Provenance(source="Yahoo Finance (fund data by Morningstar)", source_id="yahoo",
                                    timeliness=Timeliness.HISTORICAL,
                                    status=Status.PARTIAL if errors else Status.OK), errors)
