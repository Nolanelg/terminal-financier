"""Fixed income: yield curves (US Treasury, euro-area AAA, UK gilts), sovereign 10Y yields & spreads,
policy rates, inflation expectations, credit spreads."""
from __future__ import annotations

import asyncio
import bisect
from datetime import date, datetime, timedelta, timezone

from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import stats
from app.services.base import apply_meta, cached

ECB_TENORS = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "15Y", "20Y", "30Y"]
ECB_TENOR_YEARS = {"3M": 0.25, "6M": 0.5, "1Y": 1, "2Y": 2, "3Y": 3, "5Y": 5, "7Y": 7, "10Y": 10, "15Y": 15,
                   "20Y": 20, "30Y": 30}
# BoE nominal zero-coupon (spot) gilt yields; the IADB publishes the 5/10/20Y points as daily series
BOE_TENORS = {"IUDSNZC": ("5Y", 5), "IUDMNZC": ("10Y", 10), "IUDLNZC": ("20Y", 20)}
COMPARE_OFFSETS = {"1W": 7, "1M": 30, "3M": 91, "1Y": 365}


def _closest_on_or_before(dates: list[str], target: str) -> int | None:
    i = bisect.bisect_right(dates, target) - 1
    return i if i >= 0 else None


def snapshot_curves(history: list[dict]) -> dict:
    """history: [{date, curve:{tenor: y}}] ascending -> latest + comparison curves."""
    if not history:
        return {"latest": None, "compare": {}}
    dates = [h["date"] for h in history]
    latest = history[-1]
    ref = date.fromisoformat(latest["date"])
    comp = {}
    for k, days in COMPARE_OFFSETS.items():
        i = _closest_on_or_before(dates, (ref - timedelta(days=days)).isoformat())
        if i is not None:
            comp[k] = history[i]
    return {"latest": latest, "compare": comp}


async def _us_history() -> list[dict]:
    y = date.today().year
    try:
        cur, prev = await asyncio.gather(stats.treasury_curve(y), stats.treasury_curve(y - 1))
    except Exception:
        # Treasury files unreachable or moved: same CMT yields from the Fed's H.15 release via FRED
        hist = await stats.treasury_curve_from_fred((date.today() - timedelta(days=400)).isoformat())
        return [{"date": h["date"], "curve": h["curve"], "fallback": True} for h in hist]
    hist = prev + cur
    return [{"date": h["date"], "curve": {k: v for k, v in h["curve"].items()}} for h in hist]


async def _ea_history() -> list[dict]:
    start = (date.today() - timedelta(days=400)).isoformat()
    key = "B.U2.EUR.4F.G_N_A.SV_C_YM." + "+".join(f"SR_{t}" for t in ECB_TENORS)
    import csv
    import io

    from app.core.http import get_http

    r = await get_http().get(f"https://data-api.ecb.europa.eu/service/data/YC/{key}", "ecb",
                             params={"format": "csvdata", "startPeriod": start})
    by_date: dict[str, dict[str, float]] = {}
    for row in csv.DictReader(io.StringIO(r.text)):
        tenor = row["DATA_TYPE_FM"].removeprefix("SR_")
        v = stats._f(row.get("OBS_VALUE"))
        if v is not None:
            by_date.setdefault(row["TIME_PERIOD"], {})[tenor] = v
    return [{"date": d, "curve": by_date[d]} for d in sorted(by_date)]


async def _uk_history() -> list[dict]:
    start = (date.today() - timedelta(days=400)).strftime("%d/%b/%Y")
    data = await stats.boe_series(list(BOE_TENORS), start)
    by_date: dict[str, dict[str, float]] = {}
    for code, pts in data.items():
        for p in pts:
            by_date.setdefault(p["date"], {})[BOE_TENORS[code][0]] = p["value"]
    return [{"date": d, "curve": by_date[d]} for d in sorted(by_date)]


CURVES = {
    "US": ("US Treasury par yield curve", "treasury", "US Treasury (Daily Par Yield Curve Rates)",
           "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?"
           "type=daily_treasury_yield_curve", _us_history, stats.TENOR_YEARS,
           "Par yields, bond-equivalent basis, end of day."),
    "EA": ("Euro area AAA government yield curve (spot)", "ecb", "ECB Data Portal (YC dataset)",
           "https://www.ecb.europa.eu/stats/financial_markets_and_interest_rates/euro_area_yield_curves/html/index.en.html",
           _ea_history, ECB_TENOR_YEARS,
           "Svensson-fitted SPOT (zero-coupon) rates of AAA-rated euro-area central government bonds. "
           "Not directly comparable with par yields."),
    "UK": ("UK gilt nominal spot curve (5/10/20Y points)", "boe", "Bank of England (IADB)",
           "https://www.bankofengland.co.uk/statistics/yield-curves", _uk_history,
           {v[0]: v[1] for v in BOE_TENORS.values()},
           "Nominal zero-coupon gilt yields from the BoE fitted curve; only the 5, 10 and 20 year points are "
           "published as daily IADB series."),
}


async def curve(country: str) -> dict:
    title, pid, src, url, fn, tenor_years, note = CURVES[country]
    hist, meta = await cached(f"curve:{country}", 3 * 3600, fn)
    snap = snapshot_curves(hist)
    if hist and hist[-1].get("fallback"):
        src, pid, url = ("FRED (Federal Reserve H.15, constant-maturity Treasury yields) - fallback", "fred",
                         "https://fred.stlouisfed.org/categories/115")
        note = note + " Treasury files unavailable: same yields from the Fed's H.15 release (no 2M/4M points)."
    tenors = sorted({t for h in hist[-5:] for t in h["curve"]}, key=lambda t: tenor_years.get(t, 99))
    p = Provenance(source=src, source_id=pid, source_url=url, timeliness=Timeliness.EOD, frequency="D", unit="%",
                   as_of=datetime.fromisoformat(snap["latest"]["date"]).replace(tzinfo=timezone.utc)
                   if snap["latest"] else None, note=note)
    apply_meta(p, meta)
    # 10y history for the chart under the curve
    ten = "10 Yr" if country == "US" else "10Y"
    two = "2 Yr" if country == "US" else "2Y" if country == "EA" else "5Y"
    spread_series = [
        {"date": h["date"], "long": h["curve"].get(ten), "short": h["curve"].get(two),
         "spread": (h["curve"][ten] - h["curve"][two]) * 100 if ten in h["curve"] and two in h["curve"] else None}
        for h in hist
    ]
    return envelope({
        "country": country, "title": title, "tenors": tenors,
        "tenor_years": {t: tenor_years.get(t) for t in tenors},
        "latest": snap["latest"], "compare": snap["compare"],
        "spread_label": f"{ten} - {two} (bp)", "history": spread_series[-260:],
    }, p)


# ---------------------------------------------------------------------------- sovereign monitor
SOVEREIGN_10Y = [
    ("US", "United States", "IRLTLT01USM156N"), ("DE", "Germany", "IRLTLT01DEM156N"),
    ("FR", "France", "IRLTLT01FRM156N"), ("IT", "Italy", "IRLTLT01ITM156N"), ("ES", "Spain", "IRLTLT01ESM156N"),
    ("UK", "United Kingdom", "IRLTLT01GBM156N"), ("JP", "Japan", "IRLTLT01JPM156N"),
]


async def sovereigns() -> dict:
    async def one(sid):
        res, _ = await cached(f"fred:{sid}", 12 * 3600, lambda: stats.fred_series(sid, start="2000-01-01"))
        return res["points"]

    res = await asyncio.gather(*(one(s) for _, _, s in SOVEREIGN_10Y), return_exceptions=True)
    rows, errors, series = [], [], {}
    for (c, name, sid), pts in zip(SOVEREIGN_10Y, res):
        if isinstance(pts, BaseException) or not pts:
            errors.append(f"{c}: {pts}")
            continue
        series[c] = pts
    de = {p["date"]: p["value"] for p in series.get("DE", [])}
    for c, name, sid in SOVEREIGN_10Y:
        pts = series.get(c)
        if not pts:
            continue
        last = pts[-1]
        prev_y = next((p for p in reversed(pts) if p["date"] <= f"{int(last['date'][:4]) - 1}{last['date'][4:]}"), None)
        rows.append({
            "country": c, "name": name, "series_id": sid, "date": last["date"], "yield": last["value"],
            "chg_1y_bp": (last["value"] - prev_y["value"]) * 100 if prev_y else None,
            "spread_vs_de_bp": (last["value"] - de[last["date"]]) * 100 if c != "DE" and last["date"] in de else None,
            "history": [p for p in pts if p["date"] >= f"{date.today().year - 10}"],
        })
    p = Provenance(source="FRED (OECD Main Economic Indicators)", source_id="fred", timeliness=Timeliness.HISTORICAL,
                   frequency="M", unit="%",
                   source_url="https://fred.stlouisfed.org/searchresults/?st=IRLTLT01",
                   note="Long-term (~10Y) government bond yields, MONTHLY AVERAGES (OECD definition). Daily sovereign "
                        "quotes outside US/EA/UK require paid feeds. Spreads vs Bund computed on the same month.",
                   status=Status.PARTIAL if errors else Status.HISTORICAL)
    return envelope(rows, p, errors)


# ---------------------------------------------------------------------------- key rates dashboard
KEY_SERIES = [
    # id, label, group, fred id, unit (grouped for display)
    ("fed_upper", "Fed funds target - upper", "Policy rates", "DFEDTARU", "%"),
    ("fed_lower", "Fed funds target - lower", "Policy rates", "DFEDTARL", "%"),
    ("ecb_dfr", "ECB deposit facility rate", "Policy rates", "ECBDFR", "%"),
    ("ecb_mro", "ECB main refinancing rate", "Policy rates", "ECBMRRFR", "%"),
    ("effr", "Effective fed funds rate", "Money market", "EFFR", "%"),
    ("sofr", "SOFR", "Money market", "SOFR", "%"),
    ("estr", "EUR short-term rate (EUR STR)", "Money market", "ECBESTRVOLWGTTRMDMNRT", "%"),
    ("sonia", "SONIA", "Money market", "IUDSOIA", "%"),
    ("t10y2y", "US 10Y - 2Y", "Curve spreads", "T10Y2Y", "pp"),
    ("t10y3m", "US 10Y - 3M", "Curve spreads", "T10Y3M", "pp"),
    ("t5yie", "US 5Y breakeven inflation", "Inflation expectations", "T5YIE", "%"),
    ("t10yie", "US 10Y breakeven inflation", "Inflation expectations", "T10YIE", "%"),
    ("t5yifr", "US 5Y5Y forward inflation", "Inflation expectations", "T5YIFR", "%"),
    ("dfii10", "US 10Y TIPS real yield", "Real yields", "DFII10", "%"),
    ("hy_oas", "US high yield OAS", "Credit spreads", "BAMLH0A0HYM2", "pp"),
    ("ig_oas", "US investment grade OAS", "Credit spreads", "BAMLC0A0CM", "pp"),
    ("euro_hy_oas", "Euro high yield OAS", "Credit spreads", "BAMLHE00EHYIOAS", "pp"),
]


async def key_rates() -> dict:
    start = f"{date.today().year - 5}-01-01"

    async def one(sid):
        res, _ = await cached(f"fred:{sid}:{start}", 6 * 3600, lambda: stats.fred_series(sid, start=start))
        return res["points"]

    res = await asyncio.gather(*(one(k[3]) for k in KEY_SERIES), return_exceptions=True)
    rows, errors = [], []
    for (kid, label, group, sid, unit), pts in zip(KEY_SERIES, res):
        if isinstance(pts, BaseException) or not pts:
            errors.append(f"{sid}: {'no data' if not isinstance(pts, BaseException) else pts}")
            rows.append({"id": kid, "label": label, "group": group, "series_id": sid, "unit": unit, "value": None})
            continue
        last = pts[-1]
        d = date.fromisoformat(last["date"])

        def ago(days):
            i = bisect.bisect_right([p["date"] for p in pts], (d - timedelta(days=days)).isoformat()) - 1
            return pts[i]["value"] if i >= 0 else None

        rows.append({
            "id": kid, "label": label, "group": group, "series_id": sid, "unit": unit, "date": last["date"],
            "value": last["value"], "chg_1m_bp": (last["value"] - ago(30)) * 100 if ago(30) is not None else None,
            "chg_1y_bp": (last["value"] - ago(365)) * 100 if ago(365) is not None else None,
            "history": pts[-520:],
        })
    p = Provenance(source="FRED (St. Louis Fed; original sources: Fed, ECB, BoE, ICE BofA)", source_id="fred",
                   timeliness=Timeliness.EOD, frequency="D", source_url="https://fred.stlouisfed.org",
                   note="Daily series published with a 1-day lag. ICE BofA OAS indices: option-adjusted spreads in "
                        "percentage points.", status=Status.PARTIAL if errors else Status.OK)
    return envelope(rows, p, errors)
