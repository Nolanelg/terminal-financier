"""Statistical / institutional connectors: FRED, ECB, Eurostat, IMF, World Bank,
US Treasury yield curve, Bank of England IADB.

All return a normalized series: ``{"points": [{"date": "YYYY-MM-DD", "value": float}], ...meta}``
with points sorted ascending and missing observations dropped (never interpolated).
"""
from __future__ import annotations

import asyncio
import csv
import io
from datetime import date, datetime
from typing import Any

from app.config import get_settings
from app.core.http import UpstreamError, get_http


def _f(x: Any) -> float | None:
    try:
        if x in (None, "", ".", "NaN", "NA", "n/a"):
            return None
        return float(x)
    except (TypeError, ValueError):
        return None


def _period_to_date(p: str) -> str:
    """Normalize SDMX/Eurostat periods: 2024, 2024-Q3, 2024-07, 2024M07, 2024-07-15."""
    p = p.strip()
    if len(p) == 4 and p.isdigit():
        return f"{p}-01-01"
    if "-Q" in p or "Q" in p[4:6]:
        y, q = p.replace("-", "").split("Q")
        return f"{y}-{(int(q) - 1) * 3 + 1:02d}-01"
    if len(p) == 7 and p[4] in "-M":
        return f"{p[:4]}-{p[5:7]}-01"
    if len(p) >= 10:
        return p[:10]
    return p


# ----------------------------------------------------------------------------- FRED
FRED_TRANSFORMS = {"lin", "chg", "ch1", "pch", "pc1", "pca", "cch", "cca", "log"}


async def fred_series(series_id: str, transform: str | None = None, start: str | None = None) -> dict:
    params = {"id": series_id}
    if transform:
        if transform not in FRED_TRANSFORMS:
            raise ValueError(f"unknown FRED transformation {transform}")
        params["transformation"] = transform
    if start:
        params["cosd"] = start
    r = await get_http().get("https://fred.stlouisfed.org/graph/fredgraph.csv", "fred", params=params)
    if not r.text.lstrip().startswith(("observation_date", "DATE")):
        raise UpstreamError("fred", f"unexpected response for {series_id}")
    rows = list(csv.reader(io.StringIO(r.text)))
    pts = [{"date": d, "value": v} for d, raw in rows[1:] if (v := _f(raw)) is not None]
    return {"points": pts, "source_url": f"https://fred.stlouisfed.org/series/{series_id}"}


async def fred_metadata(series_id: str) -> dict | None:
    key = get_settings().fred_api_key
    if not key:
        return None
    r = await get_http().get(
        "https://api.stlouisfed.org/fred/series", "fred",
        params={"series_id": series_id, "api_key": key, "file_type": "json"},
    )
    s = (r.json().get("seriess") or [None])[0]
    return s


# ----------------------------------------------------------------------------- ECB
async def ecb_series(flow: str, key: str, start: str | None = None, last_n: int | None = None) -> dict:
    params: dict[str, Any] = {"format": "csvdata"}
    if start:
        params["startPeriod"] = start
    if last_n:
        params["lastNObservations"] = last_n
    r = await get_http().get(f"https://data-api.ecb.europa.eu/service/data/{flow}/{key}", "ecb", params=params)
    rows = list(csv.DictReader(io.StringIO(r.text)))
    if not rows:
        raise UpstreamError("ecb", f"empty series {flow}.{key}")
    pts = [
        {"date": _period_to_date(row["TIME_PERIOD"]), "value": v}
        for row in rows
        if (v := _f(row.get("OBS_VALUE"))) is not None
    ]
    pts.sort(key=lambda p: p["date"])
    return {
        "points": pts,
        "title": rows[0].get("TITLE"),
        "title_long": rows[0].get("TITLE_COMPL"),
        "unit": rows[0].get("UNIT"),
        "source_url": f"https://data.ecb.europa.eu/data/datasets/{flow}/{flow}.{key}",
    }


# ----------------------------------------------------------------------------- Eurostat (JSON-stat 2.0)
def parse_jsonstat(d: dict) -> list[dict]:
    """Parse a Eurostat JSON-stat response where every non-time dimension has exactly one category."""
    dims = d["id"]
    sizes = d["size"]
    for name, size in zip(dims, sizes):
        if name != "time" and size != 1:
            raise UpstreamError("eurostat", f"ambiguous query: dimension {name} has {size} categories")
    time_idx = d["dimension"]["time"]["category"]["index"]
    values = d.get("value") or {}
    pts = []
    for period, idx in time_idx.items():
        v = values.get(str(idx)) if isinstance(values, dict) else (values[idx] if idx < len(values) else None)
        if v is not None:
            pts.append({"date": _period_to_date(period), "value": float(v)})
    return sorted(pts, key=lambda p: p["date"])


async def eurostat_series(dataset: str, filters: dict[str, str], since: str | None = None) -> dict:
    params = dict(filters)
    if since:
        params["sinceTimePeriod"] = since
    r = await get_http().get(
        f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}", "eurostat",
        params=params,
    )
    d = r.json()
    if "error" in d:
        raise UpstreamError("eurostat", str(d["error"])[:200])
    return {
        "points": parse_jsonstat(d),
        "title": d.get("label"),
        "last_updated": d.get("updated"),
        "source_url": f"https://ec.europa.eu/eurostat/databrowser/view/{dataset}/default/table",
    }


# ----------------------------------------------------------------------------- IMF DataMapper
async def imf_indicator(indicator: str) -> dict[str, dict[str, float]]:
    # User-Agent chosen per host in core/http.py (the IMF CDN rejects our default one)
    r = await get_http().get(f"https://www.imf.org/external/datamapper/api/v1/{indicator}", "imf",
                             headers={"Accept": "application/json"})
    vals = (r.json().get("values") or {}).get(indicator) or {}
    return vals  # {country: {year: value}}


# ----------------------------------------------------------------------------- World Bank
async def worldbank_series(country: str, indicator: str) -> dict:
    r = await get_http().get(
        f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}", "worldbank",
        params={"format": "json", "per_page": 100},
    )
    body = r.json()
    if not isinstance(body, list) or len(body) < 2 or body[1] is None:
        raise UpstreamError("worldbank", f"no data for {country}/{indicator}")
    pts = [{"date": f"{o['date']}-01-01", "value": float(o["value"])} for o in body[1] if o.get("value") is not None]
    pts.sort(key=lambda p: p["date"])
    return {"points": pts, "title": body[1][0]["indicator"]["value"] if body[1] else indicator,
            "source_url": f"https://data.worldbank.org/indicator/{indicator}?locations={country}"}


# World Bank equivalents of the IMF WEO indicators (fallback when the IMF API is unreachable).
# Definitions differ slightly: debt & balance are CENTRAL government (IMF: general government),
# unemployment is the ILO modelled estimate; no projections.
WB_FOR_IMF = {
    "NGDP_RPCH": "NY.GDP.MKTP.KD.ZG", "PCPIPCH": "FP.CPI.TOTL.ZG", "LUR": "SL.UEM.TOTL.ZS",
    "GGXWDG_NGDP": "GC.DOD.TOTL.GD.ZS", "GGXCNL_NGDP": "GC.NLD.TOTL.GD.ZS", "BCA_NGDPD": "BN.CAB.XOKA.GD.ZS",
}
WB_COUNTRY = {"USA": "USA", "EURO": "EMU", "FRA": "FRA", "DEU": "DEU", "GBR": "GBR", "JPN": "JPN", "CHN": "CHN"}


async def worldbank_as_imf(indicator: str) -> dict[str, dict[str, float]]:
    """Same shape as imf_indicator ({imf_country_code: {year: value}}) from the World Bank API."""
    wb = WB_FOR_IMF[indicator]
    countries = ";".join(WB_COUNTRY.values())
    r = await get_http().get(f"https://api.worldbank.org/v2/country/{countries}/indicator/{wb}", "worldbank",
                             params={"format": "json", "per_page": 2000, "date": "1990:2035"})
    body = r.json()
    if not isinstance(body, list) or len(body) < 2 or not body[1]:
        raise UpstreamError("worldbank", f"no data for {wb}")
    back = {v: k for k, v in WB_COUNTRY.items()}
    out: dict[str, dict[str, float]] = {}
    for o in body[1]:
        code = back.get(o.get("countryiso3code") or "") or back.get((o.get("country") or {}).get("id", ""))
        if code is None and (o.get("countryiso3code") == "EMU" or (o.get("country") or {}).get("id") == "XC"):
            code = "EURO"
        if code and o.get("value") is not None:
            out.setdefault(code, {})[o["date"]] = float(o["value"])
    return out


# ----------------------------------------------------------------------------- US Treasury par curve
TREASURY_TENORS = ["1 Mo", "1.5 Month", "2 Mo", "3 Mo", "4 Mo", "6 Mo", "1 Yr", "2 Yr", "3 Yr", "5 Yr", "7 Yr",
                   "10 Yr", "20 Yr", "30 Yr"]
TENOR_YEARS = {"1 Mo": 1 / 12, "1.5 Month": 1.5 / 12, "2 Mo": 2 / 12, "3 Mo": 0.25, "4 Mo": 4 / 12, "6 Mo": 0.5,
               "1 Yr": 1, "2 Yr": 2, "3 Yr": 3, "5 Yr": 5, "7 Yr": 7, "10 Yr": 10, "20 Yr": 20, "30 Yr": 30}


# Column labels seen across Treasury file versions -> canonical tenor label
TREASURY_ALIASES = {"1.5 Mo": "1.5 Month"}


def parse_treasury_csv(text: str) -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))
    out = []
    for row in rows:
        row = {TREASURY_ALIASES.get((k or "").strip(), (k or "").strip()): v for k, v in row.items()}
        try:
            d = datetime.strptime(row["Date"], "%m/%d/%Y").date().isoformat()
        except (KeyError, ValueError):
            continue
        curve = {t: _f(row.get(t)) for t in TREASURY_TENORS if _f(row.get(t)) is not None}
        if curve:
            out.append({"date": d, "curve": curve})
    return sorted(out, key=lambda r: r["date"])


TREASURY_BASE = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates"


async def treasury_curve(year: int | None = None) -> list[dict]:
    """Daily par yield curve for one year. Since Nov 2026 the Treasury publishes yearly archive files; the
    former CSV export is kept as a second attempt."""
    year = year or date.today().year
    http = get_http()
    try:
        r = await http.get(f"{TREASURY_BASE}/daily-treasury-rate-archives/par-yield-curve-rates-{year}.csv",
                           "treasury", retries=1)
        rows = parse_treasury_csv(r.text)
        if rows:
            return rows
    except UpstreamError:
        pass
    r = await http.get(f"{TREASURY_BASE}/daily-treasury-rates.csv/{year}/all", "treasury", retries=1,
                       params={"type": "daily_treasury_yield_curve", "field_tdr_date_value": year, "page": "",
                               "_format": "csv"})
    rows = parse_treasury_csv(r.text)
    if not rows:
        raise UpstreamError("treasury", f"no par yield curve data for {year}")
    return rows


# Same constant-maturity Treasury yields, as published by the Federal Reserve (H.15) on FRED: fallback source.
FRED_CMT = {"1 Mo": "DGS1MO", "3 Mo": "DGS3MO", "6 Mo": "DGS6MO", "1 Yr": "DGS1", "2 Yr": "DGS2", "3 Yr": "DGS3",
            "5 Yr": "DGS5", "7 Yr": "DGS7", "10 Yr": "DGS10", "20 Yr": "DGS20", "30 Yr": "DGS30"}


async def treasury_curve_from_fred(start: str) -> list[dict]:
    import asyncio as _a

    res = await _a.gather(*(fred_series(sid, start=start) for sid in FRED_CMT.values()))
    by_date: dict[str, dict[str, float]] = {}
    for tenor, r in zip(FRED_CMT, res):
        for p in r["points"]:
            by_date.setdefault(p["date"], {})[tenor] = p["value"]
    return [{"date": d, "curve": c} for d, c in sorted(by_date.items()) if len(c) >= 6]


# ----------------------------------------------------------------------------- Bank of England IADB
def parse_boe_csv(text: str) -> dict[str, list[dict]]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or rows[0][0].strip().lstrip("\ufeff").upper() != "DATE":
        raise UpstreamError("boe", f"unexpected IADB response: {text[:80]!r}")
    codes = rows[0][1:]
    out: dict[str, list[dict]] = {c: [] for c in codes}
    for row in rows[1:]:
        try:
            d = datetime.strptime(row[0], "%d %b %Y").date().isoformat()
        except ValueError:
            continue
        for c, raw in zip(codes, row[1:]):
            v = _f(raw)
            if v is not None:
                out[c].append({"date": d, "value": v})
    return out


async def boe_series(codes: list[str], date_from: str = "01/Jan/2000") -> dict[str, list[dict]]:
    last_exc: Exception | None = None
    for _ in range(3):  # the IADB occasionally answers an HTML holding page under load
        try:
            return await _boe_once(codes, date_from)
        except UpstreamError as exc:
            last_exc = exc
            await asyncio.sleep(1.0)
    assert last_exc
    raise last_exc


async def _boe_once(codes: list[str], date_from: str) -> dict[str, list[dict]]:
    r = await get_http().get(
        "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp", "boe",
        params={"csv.x": "yes", "Datefrom": date_from, "Dateto": "now", "SeriesCodes": ",".join(codes),
                "CSVF": "TN", "UsingCodes": "Y", "VPD": "Y", "VFD": "N"},
    )
    return parse_boe_csv(r.text)
