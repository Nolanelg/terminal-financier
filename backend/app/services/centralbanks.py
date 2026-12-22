"""Central banks: policy rates & decision history, meeting calendars, official communications, balance sheets."""
from __future__ import annotations

import asyncio
from datetime import date

from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import cbsites, stats
from app.services.base import cached

BANKS = [
    {"id": "FED", "name": "Federal Reserve", "country": "US", "currency": "USD",
     "rate_label": "Fed funds target range (upper bound)", "rate": ("fred", "DFEDTARU"), "rate_lower": ("fred", "DFEDTARL"),
     "balance_sheet": ("fred", "WALCL", "USD millions", "W"), "feeds": ["fed_press", "fed_speeches"],
     "links": {"Monetary policy": "https://www.federalreserve.gov/monetarypolicy.htm",
               "FOMC calendar & minutes": cbsites.FOMC_URL,
               "Speeches": "https://www.federalreserve.gov/newsevents/speeches.htm",
               "H.4.1 balance sheet": "https://www.federalreserve.gov/releases/h41/"}},
    {"id": "ECB", "name": "European Central Bank", "country": "EA", "currency": "EUR",
     "rate_label": "Deposit facility rate", "rate": ("fred", "ECBDFR"), "rate_mro": ("fred", "ECBMRRFR"),
     "balance_sheet": ("fred", "ECBASSETSW", "EUR millions", "W"), "feeds": ["ecb_press", "ecb_blog"],
     "links": {"Monetary policy decisions": "https://www.ecb.europa.eu/press/govcdec/mopo/html/index.en.html",
               "Meeting calendar": cbsites.ECB_URL,
               "Accounts of meetings": "https://www.ecb.europa.eu/press/accounts/html/index.en.html",
               "Speeches": "https://www.ecb.europa.eu/press/key/html/index.en.html"}},
    {"id": "BDF", "name": "Banque de France", "country": "FR", "currency": "EUR",
     "rate_label": "Eurosystem member - ECB deposit facility rate applies", "rate": ("fred", "ECBDFR"),
     "balance_sheet": None, "feeds": [],
     "links": {"Publications": "https://www.banque-france.fr/fr/publications-et-statistiques/publications",
               "Webstat (statistics)": "https://webstat.banque-france.fr/",
               "Discours": "https://www.banque-france.fr/fr/interventions-gouverneur"},
     "note": "The Banque de France implements the single monetary policy decided by the ECB Governing Council. "
             "Its website has no feed reachable from the default configuration; links open the official pages."},
    {"id": "BOE", "name": "Bank of England", "country": "UK", "currency": "GBP", "rate_label": "Bank Rate",
     "rate": ("boe", "IUDBEDR"), "balance_sheet": None, "feeds": ["boe_news", "boe_speeches", "boe_pubs"],
     "links": {"Monetary policy": "https://www.bankofengland.co.uk/monetary-policy",
               "MPC dates": "https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates",
               "Monetary Policy Summary & minutes": "https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes"}},
    {"id": "BOJ", "name": "Bank of Japan", "country": "JP", "currency": "JPY",
     "rate_label": "Uncollateralised overnight call rate (monthly avg, market)", "rate": ("fred", "IRSTCI01JPM156N"),
     "balance_sheet": ("fred", "JPNASSETS", "JPY 100 millions", "M"), "feeds": [],
     "links": {"Monetary policy": "https://www.boj.or.jp/en/mopo/index.htm",
               "MPM schedule": "https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm",
               "Statements": "https://www.boj.or.jp/en/mopo/mpmdeci/index.htm"},
     "note": "Rate shown is the OECD monthly average of the overnight call rate, the BoJ's operating target."},
    {"id": "PBOC", "name": "People's Bank of China", "country": "CN", "currency": "CNY",
     "rate_label": "Discount rate (IMF IFS) - LPR / 7-day repo not available from a free API",
     "rate": ("fred", "INTDSRCNM193N"), "balance_sheet": None, "feeds": [],
     "links": {"Monetary policy": "http://www.pbc.gov.cn/en/3688229/3688311/index.html",
               "Loan Prime Rate (NIFC)": "https://www.chinamoney.com.cn/english/bmklpr/"},
     "note": "The PBoC's main policy signals (7-day reverse repo, LPR) are not published through a free "
             "machine-readable API; the IMF discount-rate series is shown and is updated with a long lag."},
]


def rate_changes(points: list[dict], min_change: float = 0.0001) -> list[dict]:
    """Derive policy decisions (level changes) from a step-function rate series. Pure & unit-tested."""
    out = []
    prev = None
    for p in points:
        if prev is not None and abs(p["value"] - prev["value"]) >= min_change:
            out.append({"date": p["date"], "from": prev["value"], "to": p["value"],
                        "change_bp": round((p["value"] - prev["value"]) * 100, 2)})
        prev = p
    return out


def compress_steps(points: list[dict]) -> list[dict]:
    """Keep only the observations where a step series changes (+ first and last): identical when drawn as a
    step chart, ~100x smaller for daily policy-rate series."""
    out: list[dict] = []
    for i, p in enumerate(points):
        if i == 0 or i == len(points) - 1 or p["value"] != points[i - 1]["value"]:
            out.append(p)
    return out


async def _series(spec: tuple) -> list[dict]:
    provider, sid = spec[0], spec[1]
    if provider == "fred":
        res, _ = await cached(f"fred:{sid}:cb", 6 * 3600, lambda: stats.fred_series(sid, start="1999-01-01"))
        return res["points"]
    if provider == "boe":
        res, _ = await cached(f"boe:{sid}", 6 * 3600, lambda: stats.boe_series([sid], "01/Jan/1999"))
        return res[sid]
    raise ValueError(provider)


async def meetings() -> tuple[list[dict], list[str]]:
    errors = []
    out = []
    for name, fn in (("FOMC", cbsites.fomc_meetings), ("ECB", cbsites.ecb_meetings)):
        try:
            m, _ = await cached(f"cbcal:{name}", 24 * 3600, fn)
            out += m
        except Exception as exc:
            errors.append(f"{name} calendar: {exc}")
    return sorted(out, key=lambda x: x["start"]), errors


async def overview() -> dict:
    async def bank_row(b: dict) -> dict:
        row = {k: b[k] for k in ("id", "name", "country", "currency", "rate_label", "links")}
        row["note"] = b.get("note")
        try:
            pts = await _series(b["rate"])
            # daily step series -> decisions; monthly averages (BoJ/PBoC) -> only show level & changes
            row["rate"] = pts[-1] if pts else None
            row["decisions"] = rate_changes(pts)[-25:][::-1] if b["rate"][0] in ("fred", "boe") and b["id"] in (
                "FED", "ECB", "BOE", "BDF") else []
            row["history"] = compress_steps(pts) if b["id"] in ("FED", "ECB", "BOE", "BDF") else pts[-300:]
            row["rate_status"] = "ok"
            last = date.fromisoformat(pts[-1]["date"]) if pts else None
            if last and (date.today() - last).days > 120:
                row["rate_status"] = "stale"
        except Exception as exc:
            row["rate"], row["decisions"], row["history"], row["rate_status"] = None, [], [], f"error: {exc}"
        if b.get("rate_lower"):
            try:
                lo = await _series(b["rate_lower"])
                row["rate_lower"] = lo[-1] if lo else None
            except Exception:
                row["rate_lower"] = None
        if b.get("balance_sheet"):
            spec = b["balance_sheet"]
            try:
                bs = await _series(spec)
                row["balance_sheet"] = {"unit": spec[2], "freq": spec[3], "series_id": spec[1],
                                        "points": bs[-600:]}
            except Exception as exc:
                row["balance_sheet"] = {"error": str(exc)}
        row["feeds"] = b["feeds"]
        return row

    rows = await asyncio.gather(*(bank_row(b) for b in BANKS))
    mtg, errors = await meetings()
    today = date.today().isoformat()
    for r in rows:
        bank = "ECB" if r["id"] == "BDF" else r["id"]  # the BdF applies the ECB Governing Council decisions
        upcoming = [m for m in mtg if m["bank"] == bank and m["end"] >= today]
        r["next_meeting"] = upcoming[0] if upcoming else None
    p = Provenance(source="FRED / Bank of England / Fed & ECB websites", source_id="cb_sites",
                   timeliness=Timeliness.EOD,
                   note="Decision history derived from changes in the official policy-rate series, dated on the EFFECTIVE "
                        "date of the new rate (often the day after the announcement), not from press releases. Meeting calendars parsed from official pages (Fed, ECB); other banks: "
                        "official links.", status=Status.PARTIAL if errors else Status.OK)
    return envelope({"banks": rows, "meetings": [m for m in mtg if m["end"] >= f"{date.today().year - 1}"]}, p,
                    errors)
