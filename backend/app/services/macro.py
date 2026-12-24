"""Macroeconomic data service: fetch any catalogued series, dashboards, cross-country comparison."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException

from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import stats
from app.services.base import apply_meta, cached
from app.services.macro_catalog import BY_ID, CATEGORIES, COUNTRIES, IMF_INDICATORS, POLARITY, SERIES, Series

# Maximum normal age of the last observation per frequency before a series is flagged STALE.
# Age is measured from the END of the last observed period.
MAX_AGE_DAYS = {"D": 10, "W": 21, "M": 80, "Q": 190, "A": 550}
PERIOD_MONTHS = {"M": 1, "Q": 3, "A": 12}
EA_GEOS = ["EA21", "EA20", "EA"]
SOURCE_NAMES = {"fred": "FRED (St. Louis Fed)", "eurostat": "Eurostat", "ecb": "ECB Data Portal",
                "boe": "Bank of England", "imf": "IMF DataMapper (WEO)"}
TTL = {"D": 3 * 3600, "W": 6 * 3600, "M": 6 * 3600, "Q": 12 * 3600, "A": 24 * 3600}


def staleness(last: str | None, freq: str, today: date | None = None) -> tuple[bool, int | None]:
    if not last:
        return True, None
    today = today or date.today()
    d = date.fromisoformat(last[:10])
    months = PERIOD_MONTHS.get(freq, 0)
    if months:  # move to the last day of the period
        m = d.month - 1 + months
        d = date(d.year + m // 12, m % 12 + 1, 1) - timedelta(days=1)
    age = (today - d).days
    return age > MAX_AGE_DAYS.get(freq, 400), age


async def _fetch(s: Series, start: str | None = None) -> dict:
    q = s.query
    if s.provider == "fred":
        return await stats.fred_series(q["id"], q.get("transform"))
    if s.provider == "eurostat":
        if q["filters"].get("geo") != "EA20":
            return await stats.eurostat_series(q["dataset"], q["filters"], since=start or "1995")
        # Euro area: the aggregate code changed when the area enlarged (EA20 -> EA21 in 2026) and datasets
        # migrate at different speeds. Fetch the candidates and keep the ONE with the most recent observation
        # (series are never spliced together).
        cands = await asyncio.gather(*(stats.eurostat_series(q["dataset"], {**q["filters"], "geo": g},
                                                              since=start or "1995") for g in EA_GEOS),
                                     return_exceptions=True)
        best, best_geo = None, None
        for g, c in zip(EA_GEOS, cands):
            if isinstance(c, BaseException) or not c["points"]:
                continue
            if best is None or c["points"][-1]["date"] > best["points"][-1]["date"]:
                best, best_geo = c, g
        if best is None:
            raise HTTPException(503, f"no euro-area aggregate available for {q['dataset']}")
        best["geo_used"] = best_geo
        return best
    if s.provider == "ecb":
        return await stats.ecb_series(q["flow"], q["key"], start=start or "1999-01-01")
    if s.provider == "boe":
        pts = (await stats.boe_series([q["code"]], "01/Jan/1990"))[q["code"]]
        return {"points": pts, "source_url": "https://www.bankofengland.co.uk/boeapps/database/"}
    if s.provider == "imf":
        (vals, fallback), _ = await cached(f"annual:{q['indicator']}", 24 * 3600,
                                           lambda: annual_indicator(q["indicator"]))
        series = vals.get(q["country"]) or {}
        pts = [{"date": f"{y}-01-01", "value": float(v)} for y, v in sorted(series.items()) if v is not None]
        if fallback:
            return {"points": pts, "fallback": True, "source_url":
                    f"https://data.worldbank.org/indicator/{stats.WB_FOR_IMF[q['indicator']]}"}
        return {"points": pts, "source_url": f"https://www.imf.org/external/datamapper/{q['indicator']}"}
    raise ValueError(s.provider)


async def annual_indicator(indicator: str) -> tuple[dict, bool]:
    """IMF WEO first; World Bank equivalent if the IMF is unreachable. Returns (values, is_fallback)."""
    try:
        return await stats.imf_indicator(indicator), False
    except Exception:
        return await stats.worldbank_as_imf(indicator), True


FALLBACK_NOTE = ("IMF DataMapper unavailable: World Bank equivalent shown instead (actual data only, no projections; "
                 "debt/balance = central government, unemployment = ILO modelled estimate).")


def _meta(s: Series) -> dict:
    return {"id": s.id, "country": s.country, "country_name": COUNTRIES[s.country], "indicator": s.indicator,
            "name": s.name, "category": s.category, "provider": s.provider, "source": SOURCE_NAMES[s.provider],
            "unit": s.unit, "frequency": s.freq, "definition": s.definition,
            "polarity": POLARITY.get(s.indicator, 0), "query": s.query}


async def get_series(series_id: str) -> tuple[dict, dict]:
    s = BY_ID.get(series_id)
    if not s:
        raise HTTPException(404, f"unknown series {series_id}")
    res, meta = await cached(f"macro:{series_id}", TTL.get(s.freq, 6 * 3600), lambda: _fetch(s))
    return res, meta


def _imf_projection_cut(points: list[dict]) -> str | None:
    # IMF WEO: the current year and later are projections (latest actual = previous year at best).
    return f"{date.today().year}-01-01"


async def series(series_id: str, start: str | None = None) -> dict:
    s = BY_ID.get(series_id)
    if not s:
        raise HTTPException(404, f"unknown series {series_id}")
    try:
        res, meta = await get_series(series_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, {"status": "error", "source": SOURCE_NAMES[s.provider], "message": str(exc)[:300]})
    pts = res["points"]
    if start:
        pts = [p for p in pts if p["date"] >= start]
    last = pts[-1]["date"] if pts else None
    projection_from = _imf_projection_cut(pts) if s.provider == "imf" and not res.get("fallback") else None
    actual_pts = [p for p in pts if not projection_from or p["date"] < projection_from]
    is_stale, age = staleness(actual_pts[-1]["date"] if actual_pts else None, s.freq)
    fb = bool(res.get("fallback"))
    p = Provenance(source="World Bank (fallback)" if fb else SOURCE_NAMES[s.provider],
                   source_id="worldbank" if fb else s.provider, source_url=res.get("source_url"),
                   timeliness=Timeliness.HISTORICAL, frequency=s.freq, unit=s.unit,
                   as_of=datetime.fromisoformat(last).replace(tzinfo=timezone.utc) if last else None,
                   status=Status.HISTORICAL, note=s.definition)
    apply_meta(p, meta)
    if fb:
        p.note = FALLBACK_NOTE
    if not pts:
        p.status = Status.UNAVAILABLE
    elif is_stale and p.status != Status.STALE:
        p.status = Status.STALE
        p.note = f"{s.definition}. Last observation {age} days old: the series may be discontinued at source."
    latest = actual_pts[-1] if actual_pts else None
    prev = actual_pts[-2] if len(actual_pts) > 1 else None
    data = {
        **_meta(s),
        "points": pts,
        "latest": latest,
        "previous": prev,
        "change": (latest["value"] - prev["value"]) if latest and prev else None,
        "last_updated_at_source": res.get("last_updated"),
        "geo_used": res.get("geo_used"),
        "projection_from": projection_from,
        "stale": is_stale,
        "age_days": age,
    }
    return envelope(data, p)


def catalog() -> dict:
    return {"countries": COUNTRIES, "categories": CATEGORIES + ["IMF WEO (annual)"],
            "series": [_meta(s) for s in SERIES], "imf_indicators": IMF_INDICATORS}


async def dashboard(country: str) -> dict:
    if country not in COUNTRIES:
        raise HTTPException(404, f"country must be one of {list(COUNTRIES)}")
    items = [s for s in SERIES if s.country == country and s.provider != "imf"]
    res = await asyncio.gather(*(series(s.id, start=f"{date.today().year - 6}-01-01") for s in items),
                               return_exceptions=True)
    rows, errors = [], []
    for s, r in zip(items, res):
        if isinstance(r, BaseException):
            errors.append(f"{s.id}: {getattr(r, 'detail', r)}")
            rows.append({**_meta(s), "latest": None, "previous": None, "points": [], "status": "error"})
            continue
        d = r["data"]
        rows.append({**{k: d[k] for k in ("id", "country", "indicator", "name", "category", "source", "unit",
                                          "frequency", "definition", "polarity", "latest", "previous", "change", "stale",
                                          "age_days")},
                     "points": d["points"][-60:], "status": r["provenance"]["status"],
                     "source_url": r["provenance"]["source_url"]})
    p = Provenance(source="FRED / Eurostat / ECB / BoE", source_id="macro", timeliness=Timeliness.HISTORICAL,
                   status=Status.PARTIAL if errors else Status.HISTORICAL,
                   note="Each row has its own source, unit, frequency and definition.")
    return envelope(rows, p, errors)


async def compare_imf(indicator: str) -> dict:
    if indicator not in IMF_INDICATORS:
        raise HTTPException(404, f"indicator must be one of {list(IMF_INDICATORS)}")
    (vals, fallback), meta = await cached(f"annual:{indicator}", 24 * 3600, lambda: annual_indicator(indicator))
    from app.services.macro_catalog import IMF_CODES

    year = date.today().year
    out = {}
    for c, code in IMF_CODES.items():
        series_ = vals.get(code) or {}
        out[c] = [{"year": int(y), "value": v, "projection": int(y) >= year} for y, v in sorted(series_.items())
                  if v is not None and int(y) >= year - 25]
    name, unit = IMF_INDICATORS[indicator]
    if fallback:
        for c in out:
            out[c] = [x | {"projection": False} for x in out[c]]
        p = Provenance(source="World Bank (fallback)", source_id="worldbank", frequency="A", unit=unit,
                       source_url=f"https://data.worldbank.org/indicator/{stats.WB_FOR_IMF[indicator]}",
                       timeliness=Timeliness.HISTORICAL, status=Status.PARTIAL, note=f"{name}. {FALLBACK_NOTE}")
    else:
        p = Provenance(source="IMF DataMapper (WEO)", source_id="imf", frequency="A", unit=unit,
                       source_url=f"https://www.imf.org/external/datamapper/{indicator}",
                       timeliness=Timeliness.HISTORICAL,
                       note=f"{name}. Years >= {year} are IMF staff projections (flagged).")
    return envelope({"indicator": indicator, "name": name, "unit": unit, "countries": COUNTRIES, "series": out,
                     "fallback": fallback},
                    apply_meta(p, meta))
