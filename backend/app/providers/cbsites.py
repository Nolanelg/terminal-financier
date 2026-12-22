"""Parsers for official central-bank meeting calendars (public HTML pages)."""
from __future__ import annotations

import re
from datetime import date, datetime

from app.core.http import get_http

MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                      "September", "October", "November", "December"], 1)}
FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
ECB_URL = "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"


def parse_fomc(html: str) -> list[dict]:
    """Return FOMC meetings: [{start, end, sep (bool: Summary of Economic Projections), year}]."""
    out = []
    for block in re.split(r'<h4><a id="\d+">', html)[1:]:
        m = re.match(r"(\d{4}) FOMC Meetings", block)
        if not m:
            continue
        year = int(m.group(1))
        for mm in re.finditer(
            r'fomc-meeting__month[^>]*><strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>([^<]+)<',
            block, re.S,
        ):
            month_txt, days_txt = mm.group(1), mm.group(2).strip()
            sep = "*" in days_txt
            unscheduled = "(" in days_txt or "notation" in days_txt.lower()
            days_txt = days_txt.replace("*", "").strip()
            months = month_txt.split("/")
            dm = re.match(r"(\d+)(?:-(\d+))?", days_txt)
            if not dm or months[0] not in MONTHS:
                continue
            d1 = int(dm.group(1))
            d2 = int(dm.group(2) or d1)
            m1 = MONTHS[months[0]]
            m2 = MONTHS.get(months[-1], m1)
            try:
                start = date(year, m1, d1)
                end = date(year, m2, d2)
            except ValueError:
                continue
            out.append({"bank": "FED", "title": "FOMC meeting" + (" (with SEP projections)" if sep else ""),
                        "start": start.isoformat(), "end": end.isoformat(), "sep": sep,
                        "unscheduled": unscheduled, "url": FOMC_URL})
    return sorted(out, key=lambda x: x["start"])


def parse_ecb(html: str) -> list[dict]:
    """Return ECB Governing Council monetary-policy meetings (final day = decision day)."""
    out = []
    for m in re.finditer(r"<dt>\s*(\d{2}/\d{2}/\d{4})\s*</dt>\s*<dd>(.*?)</dd>", html, re.S):
        text = re.sub(r"<[^>]+>", " ", m.group(2))
        text = re.sub(r"\s+", " ", text).strip()
        if "monetary policy meeting" not in text.lower():
            continue
        d = datetime.strptime(m.group(1), "%d/%m/%Y").date()
        if "(Day 1)" in text:
            continue  # keep the decision day only
        out.append({"bank": "ECB", "title": "ECB monetary policy decision" + (
            " + press conference" if "press conference" in text.lower() else ""), "start": d.isoformat(),
            "end": d.isoformat(), "detail": text, "url": ECB_URL})
    return sorted(out, key=lambda x: x["start"])


async def fomc_meetings() -> list[dict]:
    r = await get_http().get(FOMC_URL, "cb_sites")
    return parse_fomc(r.text)


async def ecb_meetings() -> list[dict]:
    r = await get_http().get(ECB_URL, "cb_sites")
    return parse_ecb(r.text)
