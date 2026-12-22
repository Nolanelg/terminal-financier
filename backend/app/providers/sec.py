"""SEC EDGAR connector: ticker->CIK map, filings index, XBRL company facts.

As-reported US-GAAP facts are the most authoritative free source of US financial
statements. SEC fair-access policy: <= 10 req/s and a descriptive User-Agent.
"""
from __future__ import annotations

from datetime import date

from app.config import get_settings
from app.core.http import UpstreamError, get_http

PID = "sec"


def _headers() -> dict:
    ua = get_settings().sec_user_agent or "TerminalFinancier/1.0 (contact not configured: set TF_SEC_USER_AGENT)"
    return {"User-Agent": ua, "Accept": "application/json"}


async def ticker_map() -> dict[str, dict]:
    r = await get_http().get("https://www.sec.gov/files/company_tickers.json", PID, headers=_headers())
    out = {}
    for row in r.json().values():
        out[row["ticker"].upper()] = {"cik": int(row["cik_str"]), "name": row["title"], "ticker": row["ticker"]}
    return out


async def submissions(cik: int) -> dict:
    r = await get_http().get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", PID, headers=_headers())
    d = r.json()
    rec = d.get("filings", {}).get("recent", {})
    filings = []
    for i, form in enumerate(rec.get("form", [])):
        acc = rec["accessionNumber"][i]
        doc = rec["primaryDocument"][i]
        filings.append({
            "form": form,
            "filed": rec["filingDate"][i],
            "period": rec.get("reportDate", [None] * (i + 1))[i],
            "accession": acc,
            "description": rec.get("primaryDocDescription", [None] * (i + 1))[i],
            "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}",
        })
    return {
        "cik": cik,
        "name": d.get("name"),
        "sic": d.get("sic"),
        "sic_description": d.get("sicDescription"),
        "fiscal_year_end": d.get("fiscalYearEnd"),
        "state": d.get("stateOfIncorporation"),
        "exchanges": d.get("exchanges"),
        "website": d.get("website"),
        "filings": filings,
    }


# Mapping of normalized line items to US-GAAP concepts (first available wins).
GAAP_LINES: dict[str, list[str]] = {
    "Revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "CostOfRevenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "GrossProfit": ["GrossProfit"],
    "OperatingIncome": ["OperatingIncomeLoss"],
    "NetIncome": ["NetIncomeLoss", "ProfitLoss"],
    "EPSDiluted": ["EarningsPerShareDiluted"],
    "TotalAssets": ["Assets"],
    "TotalLiabilities": ["Liabilities"],
    "StockholdersEquity": ["StockholdersEquity",
                           "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "Cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "LongTermDebt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "OperatingCashFlow": ["NetCashProvidedByUsedInOperatingActivities"],
    "Capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "DividendsPaid": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
    "SharesOutstanding": ["CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"],
}


def extract_facts(facts: dict, annual: bool = True) -> dict:
    """Return {line: {period_end: value}} using 10-K (FY) or 10-Q facts, deduplicated by period end."""
    gaap = (facts.get("facts") or {}).get("us-gaap", {})
    dei = (facts.get("facts") or {}).get("dei", {})
    out: dict[str, dict[str, float]] = {}
    concepts_used: dict[str, str] = {}
    for line, concepts in GAAP_LINES.items():
        candidates: list[tuple] = []
        for concept in concepts:
            node = gaap.get(concept) or dei.get(concept)
            if not node:
                continue
            units = node.get("units", {})
            unit_key = next(iter(units), None)
            if unit_key is None:
                continue
            series: dict[str, float] = {}
            for f in units[unit_key]:
                form = f.get("form", "")
                fp = f.get("fp")
                if annual and not (form.startswith("10-K") or form.startswith("20-F")):
                    continue
                if annual and fp not in ("FY", None):
                    continue
                if not annual and not form.startswith("10-Q"):
                    continue
                # duration facts: keep ~1y spans for annual, ~3m spans for quarterly
                if "start" in f:
                    span = (date.fromisoformat(f["end"]) - date.fromisoformat(f["start"])).days
                    if annual and not 350 <= span <= 380:
                        continue
                    if not annual and not 80 <= span <= 100:
                        continue
                series[f["end"]] = float(f["val"])  # later filings overwrite (restated values)
            if series:
                candidates.append((max(series), len(series), concept, unit_key, series))
        if candidates:
            # the concept with the most recent observation wins (issuers switch concepts over time,
            # e.g. Revenues -> RevenueFromContractWithCustomerExcludingAssessedTax); never merged.
            _, _, concept, unit_key, series = max(candidates, key=lambda c: (c[0], c[1]))
            out[line] = dict(sorted(series.items()))
            concepts_used[line] = f"{concept} [{unit_key}]"
    # foreign companies file 20-F/40-F: their US listing is often an ADR worth several (or part of) ordinary shares
    annual_forms = [(f.get("filed", ""), f["form"]) for taxonomy in (facts.get("facts") or {}).values()
                    for node in taxonomy.values() for unit in node.get("units", {}).values() for f in unit
                    if f.get("form", "").startswith(("10-K", "20-F", "40-F"))]
    foreign = bool(annual_forms) and not max(annual_forms)[1].startswith("10-K")
    return {"lines": out, "concepts": concepts_used, "foreign_issuer": foreign}


async def company_facts(cik: int) -> dict:
    r = await get_http().get(
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", PID, headers=_headers()
    )
    d = r.json()
    if "facts" not in d:
        raise UpstreamError(PID, f"no XBRL facts for CIK {cik}")
    return d
