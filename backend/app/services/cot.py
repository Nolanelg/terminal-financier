"""COT panel: net positions of large traders in eight futures markets, from the CFTC reports."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException

from app.analytics import cot as calc
from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import cftc
from app.services.base import apply_meta, cached, gather_safe

SOURCE = "CFTC Commitments of Traders"
#: (name shown, report, contract code). "+" = the CFTC's own total of the standard, mini and micro contracts.
MARKETS = [
    ("S&P 500", "tff", "13874+"), ("Nasdaq 100", "tff", "20974+"), ("US 10Y Treasury", "tff", "043602"),
    ("Euro", "tff", "099741"), ("Japanese yen", "tff", "097741"),
    ("Gold", "disagg", "088691"), ("WTI crude oil", "disagg", "067651"), ("Bitcoin", "tff", "133741"),
]
CATEGORIES = {"lev": "Leveraged funds", "am": "Asset managers", "mm": "Managed money"}
TTL = 1800
MAX_AGE_DAYS = 10  # two reports a week, published two days later: even around a holiday, older means one is missing


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _comparable(reports: list[dict]) -> list[dict]:
    """Latest reports with the same contract unit: a number of $250 contracts says nothing about $50 ones."""
    n = len(reports)
    while n and reports[n - 1]["unit"] == reports[-1]["unit"]:
        n -= 1
    return reports[n:]


def _rows(market: str, code: str, reports: list[dict], categories) -> list[dict]:
    reports = _comparable(reports)
    last, out = reports[-1], []
    for c in categories:
        points = [{"date": r["date"], "net": r["net"][c], "oi": r["oi"]} for r in reports if c in r["net"]]
        if not points or points[-1]["date"] != last["date"]:
            continue  # no figure in the latest report: an older one is not shown in its place
        start = calc.window_start(last["date"])
        out.append({"id": f"{code}|{c}", "market": market, "category": CATEGORIES[c], "contract": last["name"], "unit": last["unit"],
                    "date": last["date"], "oi": last["oi"], "long": last["long"][c], "short": last["short"][c], **calc.summary(points),
                    "history": [[p["date"], p["net"], calc.share(p["net"], p["oi"])] for p in points if p["date"] >= start]})
    return out


async def report() -> dict:
    since = (_today() - timedelta(days=365 * calc.YEARS + 60)).isoformat()

    def load(kind: str):
        codes = [code for _, k, code in MARKETS if k == kind]
        return cached(f"cot:{kind}", TTL, lambda: cftc.reports(kind, codes, since))

    ok, err = await gather_safe({kind: load(kind) for kind in cftc.REPORTS})
    if not ok:
        raise HTTPException(status_code=503, detail={"status": "error", "source": SOURCE, "message": "; ".join(err.values())[:300]})
    rows: list[dict] = []
    for market, kind, code in MARKETS:
        reports = ok[kind][0].get(code) if kind in ok else None
        rows += _rows(market, code, reports, cftc.REPORTS[kind][1]) if reports else []
    if not rows:
        raise HTTPException(status_code=503, detail={"status": "error", "source": SOURCE, "message": "no position in the latest reports"})
    last = max(r["date"] for r in rows)
    for r in rows:
        r["late"] = r["date"] < last
    shown = {(r["market"], r["category"]) for r in rows}
    missing = []
    for market, kind, _ in MARKETS:
        gone = [CATEGORIES[c] for c in cftc.REPORTS[kind][1] if (market, CATEGORIES[c]) not in shown]
        missing += [market] if len(gone) == len(cftc.REPORTS[kind][1]) else [f"{market} ({c})" for c in gone]
    age = (_today() - date.fromisoformat(last)).days
    prov = Provenance(source=SOURCE, source_id="cftc", source_url=f"{cftc.SITE}/stories/s/r4w3-av2u",
                      as_of=datetime.fromisoformat(last).replace(tzinfo=timezone.utc), timeliness=Timeliness.HISTORICAL,
                      note="Futures only. Net position = long minus short contracts of the category; change against the report closest to "
                           "seven days earlier; place = 0 at the lowest and 100 at the highest net position of the last three years.")
    oldest = min((meta for _, meta in ok.values()), key=lambda m: (not m["stale"], m["stored_at"]))
    prov = apply_meta(prov, oldest)
    if prov.status != Status.STALE and age > MAX_AGE_DAYS:
        prov.status = Status.STALE
        prov.note = f"{prov.note} The latest report is {age} days old: a newer one should have been published."
    elif prov.status == Status.OK and missing:
        prov.status = Status.PARTIAL
    return envelope({"last": last, "age_days": age, "missing": missing, "rows": rows}, prov, [f"{k}: {v}" for k, v in err.items()])
