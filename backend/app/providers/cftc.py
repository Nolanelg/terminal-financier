"""CFTC Commitments of Traders, from the official public API (Socrata, no key).

Two reports, futures only. Their categories of traders are different and are never added together:
financial contracts have leveraged funds and asset managers, commodities have managed money.
"""
from __future__ import annotations

from app.core.http import UpstreamError, get_http

SITE = "https://publicreporting.cftc.gov"
#: report -> (dataset, category -> (long field, short field))
REPORTS: dict[str, tuple[str, dict[str, tuple[str, str]]]] = {
    "tff": ("gpe5-46if", {"lev": ("lev_money_positions_long", "lev_money_positions_short"),
                          "am": ("asset_mgr_positions_long", "asset_mgr_positions_short")}),
    "disagg": ("72hh-3qpy", {"mm": ("m_money_positions_long_all", "m_money_positions_short_all")}),
}
CODE, DAY, NAME, UNIT, OI = ("cftc_contract_market_code", "report_date_as_yyyy_mm_dd", "market_and_exchange_names",
                             "contract_units", "open_interest_all")
LIMIT = 5000


def _num(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


async def reports(report: str, codes: list[str], since: str) -> dict[str, list[dict]]:
    """Reports of each contract since a date, oldest first. A category with a missing figure is left out."""
    dataset, categories = REPORTS[report]
    fields = [CODE, DAY, NAME, UNIT, OI, *(f for pair in categories.values() for f in pair)]
    listed = ",".join(f"'{c}'" for c in codes)
    r = await get_http().get(f"{SITE}/resource/{dataset}.json", "cftc", params={
        "$select": ",".join(fields),
        "$where": f"{CODE} in({listed}) AND {DAY} >= '{since}T00:00:00' AND futonly_or_combined='FutOnly'",
        "$order": f"{DAY} DESC", "$limit": str(LIMIT)})
    rows = r.json()
    out: dict[str, dict[str, dict]] = {}
    for x in rows if isinstance(rows, list) else []:
        if not isinstance(x, dict) or not x.get(CODE) or not x.get(DAY):
            continue
        both = {c: (_num(x.get(a)), _num(x.get(b))) for c, (a, b) in categories.items()}
        both = {c: v for c, v in both.items() if None not in v}
        day = x[DAY][:10]
        out.setdefault(x[CODE], {})[day] = {
            "date": day, "name": x.get(NAME), "unit": x.get(UNIT), "oi": _num(x.get(OI)),
            "net": {c: a - b for c, (a, b) in both.items()},
            "long": {c: a for c, (a, _) in both.items()}, "short": {c: b for c, (_, b) in both.items()}}
    if not out:
        raise UpstreamError("cftc", f"no report in the answer ({dataset})")
    return {code: [days[d] for d in sorted(days)] for code, days in out.items()}
