"""Equities: company description, key statistics & ratios, financial statements, holders,
peers, analyst consensus (as published by Yahoo's data vendors), SEC filings, screener."""
from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

from fastapi import HTTPException

from app.core.http import UpstreamError, get_http
from app.core.provenance import Provenance, Status, Timeliness, envelope
from app.providers import sec, yahoo
from app.providers.yahoo import _num
from app.services.base import apply_meta, cached, ts_to_dt

YAHOO = dict(source="Yahoo Finance", source_id="yahoo", source_url="https://finance.yahoo.com")

SUMMARY_MODULES = [
    "assetProfile", "price", "summaryDetail", "defaultKeyStatistics", "financialData", "calendarEvents",
    "majorHoldersBreakdown", "institutionOwnership", "fundOwnership", "insiderHolders", "recommendationTrend",
    "earningsHistory", "earningsTrend", "quoteType",
]


def _g(d: dict | None, *path: str) -> Any:
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return _num(d) if isinstance(d, (dict, int, float)) and not isinstance(d, bool) else d


def _div(a: float | None, b: float | None) -> float | None:
    if a is None or b in (None, 0):
        return None
    return a / b


def _pct(a: float | None) -> float | None:
    return a * 100 if a is not None else None


async def _summary(symbol: str) -> tuple[dict, dict]:
    return await cached(f"yqs:{symbol}", 15 * 60, lambda: yahoo.quote_summary(symbol, SUMMARY_MODULES))


async def _yahoo_fundamentals(symbol: str, freq: str) -> tuple[dict, dict]:
    return await cached(f"yfund:{symbol}:{freq}", 6 * 3600, lambda: yahoo.fundamentals(symbol, freq))


async def _fundamentals(symbol: str, freq: str) -> tuple[dict, dict]:
    """Yahoo statements; a revenue or diluted EPS line that Yahoo leaves empty is taken as a whole from SEC filings
    (US listings only), and years missing from the revenue are completed (``_complete_years``). ``line_sources`` names
    the origin of every line that is not Yahoo's own."""
    fund, meta = await _yahoo_fundamentals(symbol, freq)
    inc, sources = dict(fund["statements"]["income"]), dict(fund.get("line_sources") or {})
    fund = {**fund, "statements": {**fund["statements"], "income": inc}, "line_sources": sources}
    missing = [k for k in SEC_LINES if k not in inc]
    gaps = freq == "annual" and any(p not in inc.get("TotalRevenue", {}) for p in fund["periods"])
    facts = None
    if (missing or gaps) and fund["periods"] and _us_listing(symbol):
        try:
            facts = await _sec_extract(symbol, freq == "annual")
        except Exception:  # the statements stay usable without the SEC
            pass
        if facts:
            fund["foreign_issuer"] = facts.get("foreign_issuer", False)
            for k in missing:
                line, origin = _sec_line(facts, k, fund)
                if line:
                    inc[k], sources[k] = line, origin
    if "TotalRevenue" not in inc and "OperatingRevenue" in inc:
        inc["TotalRevenue"] = inc["OperatingRevenue"]
        sources["TotalRevenue"] = "Yahoo Finance: operating revenue (total revenue not provided, may differ)"
    if gaps and "TotalRevenue" in inc:
        others = [_sec_line(facts, "TotalRevenue", fund)] if facts else []
        others.append((inc.get("OperatingRevenue", {}), "Yahoo Finance: operating revenue"))
        inc["TotalRevenue"], added = _complete_years(inc["TotalRevenue"], fund["periods"], others)
        if added:
            sources["TotalRevenue"] = "; ".join([sources.get("TotalRevenue", "Yahoo Finance"), *added])
    return fund, meta


SEC_LINES = {"TotalRevenue": "Revenue", "DilutedEPS": "EPSDiluted"}  # Yahoo line -> SEC line


def _sec_line(facts: dict, key: str, fund: dict) -> tuple[dict[str, float], str]:
    """A line filed with the SEC on the dates of the statements, and its origin; empty in another currency."""
    concept = facts["concepts"].get(SEC_LINES[key], "")
    if f"[{fund['currency']}" not in concept:
        return {}, ""
    return _match_periods(facts["lines"].get(SEC_LINES[key], {}), fund["periods"]), f"SEC EDGAR: {concept}"


def _complete_years(line: dict[str, float], periods: list[str],
                    others: list[tuple[dict[str, float], str]]) -> tuple[dict[str, float], list[str]]:
    """Years missing from ``line``, taken from the first of the other sources that has them, only if that source gives
    the same figure (within 1%) for a year of ``line``: a gap is better than a figure with another definition.
    Existing values are never replaced. Also returns the origin of the years added."""
    out, added = dict(line), []
    for values, origin in others:
        if not any(v and p in values and abs(values[p] - v) <= 0.01 * abs(v) for p, v in line.items()):
            continue
        years = [p for p in periods if p not in out and p in values]
        if years:
            out |= {p: values[p] for p in years}
            added.append(f"{', '.join(years)} from {origin}")
    return out, added


def _us_listing(symbol: str) -> bool:
    return not any(c in symbol for c in ".^=")


def _match_periods(line: dict[str, float], periods: list[str]) -> dict[str, float]:
    """SEC dates are exact (2026-09-26), Yahoo's are rounded to the month end (2026-09-30)."""
    out = {}
    for p in periods:
        near = min(line, key=lambda d: abs((date.fromisoformat(d) - date.fromisoformat(p)).days), default=None)
        if near and abs((date.fromisoformat(near) - date.fromisoformat(p)).days) <= 10:
            out[p] = line[near]
    return out


def dividend_per_share(rate: float | None, trailing: float | None, statement_cur: str | None,
                       price_cur: str | None) -> dict | None:
    """Annual dividend in the unit of the price. Yahoo publishes the trailing dividend in the currency of the statements
    (Shell: USD) and the announced one in that of the listing (Shell: GBP), in pounds even when the price is in pence.
    The trailing one is used only when both currencies are the same: converting it would also be wrong for ADRs."""
    from app.services.portfolio import _quote_ccy_adjust

    major, unit = _quote_ccy_adjust(price_cur, 1.0)
    basis = "trailing" if trailing is not None and statement_cur == major else "announced"
    published = trailing if basis == "trailing" else rate
    if published is None:
        return None
    return {"amount": published / unit, "currency": price_cur, "basis": basis, "published": published,
            "published_currency": major}


def dcf_unsuited(industry: str | None) -> str | None:
    """The activity (Yahoo's precise industry) when a DCF makes no sense: banks and insurers, whose debt is a raw
    material. Other financial companies (payment networks, asset managers, brokers, exchanges) keep theirs."""
    if industry and industry.startswith(("Banks", "Insurance")) and industry != "Insurance Brokers":
        return industry
    return None


def compute_ratios(fund: dict) -> dict[str, dict[str, float | None]]:
    """Derive standard ratios per period from normalized statements (pure function, unit-tested).

    ROIC = EBIT * (1 - effective tax rate) / invested capital (Yahoo 'InvestedCapital' =
    equity + total debt). Effective tax rate = tax provision / pretax income, clamped to [0, 50%].
    """
    st = fund["statements"]
    inc, bal, cf = st["income"], st["balance"], st["cashflow"]
    periods = fund["periods"]
    out: dict[str, dict[str, float | None]] = {}
    prev = None
    for p in periods:
        v = lambda s, k: s.get(k, {}).get(p)  # noqa: E731
        rev = v(inc, "TotalRevenue")
        ebit = v(inc, "EBIT") or v(inc, "OperatingIncome")
        ebitda = v(inc, "EBITDA") or v(inc, "NormalizedEBITDA")
        ni = v(inc, "NetIncomeCommonStockholders") or v(inc, "NetIncome")
        pretax, tax = v(inc, "PretaxIncome"), v(inc, "TaxProvision")
        tax_rate = None
        if pretax and tax is not None and pretax > 0:
            tax_rate = min(max(tax / pretax, 0.0), 0.5)
        equity = v(bal, "StockholdersEquity")
        debt = v(bal, "TotalDebt")
        cash = v(bal, "CashCashEquivalentsAndShortTermInvestments") or v(bal, "CashAndCashEquivalents")
        invested = v(bal, "InvestedCapital") or ((equity or 0) + (debt or 0) if equity is not None else None)
        fcf = v(cf, "FreeCashFlow")
        if fcf is None and v(cf, "OperatingCashFlow") is not None and v(cf, "CapitalExpenditure") is not None:
            fcf = v(cf, "OperatingCashFlow") + v(cf, "CapitalExpenditure")
        r = {
            "revenue": rev,
            "ebitda": ebitda,
            "ebit": ebit,
            "net_income": ni,
            "fcf": fcf,
            "eps_diluted": v(inc, "DilutedEPS"),
            "gross_margin": _pct(_div(v(inc, "GrossProfit"), rev)),
            "ebitda_margin": _pct(_div(ebitda, rev)),
            "operating_margin": _pct(_div(ebit, rev)),
            "net_margin": _pct(_div(ni, rev)),
            "fcf_margin": _pct(_div(fcf, rev)),
            "roe": _pct(_div(ni, equity)),
            "roic": _pct(_div(ebit * (1 - (tax_rate if tax_rate is not None else 0.21)), invested))
            if ebit is not None and invested else None,
            "effective_tax_rate": _pct(tax_rate),
            "debt_to_equity": _div(debt, equity),
            "net_debt": (debt - cash) if debt is not None and cash is not None else None,
            "net_debt_to_ebitda": _div((debt - cash) if debt is not None and cash is not None else None, ebitda),
            "current_ratio": _div(v(bal, "CurrentAssets"), v(bal, "CurrentLiabilities")),
            "capex": v(cf, "CapitalExpenditure"),
            "shares_diluted": v(inc, "DilutedAverageShares"),
            "revenue_growth": None,
            "net_income_growth": None,
            "eps_growth": None,
        }
        if prev:
            r["revenue_growth"] = _pct(_div(rev - prev["revenue"], abs(prev["revenue"]))) if rev is not None and prev[
                "revenue"] else None
            r["net_income_growth"] = _pct(_div(ni - prev["net_income"], abs(prev["net_income"]))) if (
                ni is not None and prev["net_income"]) else None
            r["eps_growth"] = _pct(_div(r["eps_diluted"] - prev["eps_diluted"], abs(prev["eps_diluted"]))) if (
                r["eps_diluted"] is not None and prev["eps_diluted"]) else None
        out[p] = r
        prev = r
    return out


async def profile(symbol: str) -> dict:
    refusal = None
    try:
        s, meta = await _summary(symbol)
    except UpstreamError as exc:
        refusal, s, meta = exc, {}, {}
    ap = s.get("assetProfile") or {}
    pr = s.get("price") or {}
    sd = s.get("summaryDetail") or {}
    ks = s.get("defaultKeyStatistics") or {}
    fd = s.get("financialData") or {}
    ce = s.get("calendarEvents") or {}
    mh = s.get("majorHoldersBreakdown") or {}

    # latest annual fundamentals for ROIC & historical growth (best effort)
    ratios_latest: dict[str, Any] = {}
    fund, fund_err = None, None
    try:
        fund, _ = await _fundamentals(symbol, "annual")
        ratios = compute_ratios(fund)
        if ratios:
            last_p = sorted(ratios)[-1]
            ratios_latest = {"period": last_p, **ratios[last_p], "line_sources": fund["line_sources"]}
            revs = [ratios[p]["revenue"] for p in sorted(ratios) if ratios[p]["revenue"]]
            if len(revs) >= 3 and revs[0] > 0:
                ratios_latest["revenue_cagr"] = ((revs[-1] / revs[0]) ** (1 / (len(revs) - 1)) - 1) * 100
                ratios_latest["revenue_cagr_years"] = len(revs) - 1
    except Exception as exc:
        fund_err = str(exc)

    price = _g(pr, "regularMarketPrice")
    mcap = _g(pr, "marketCap") or _g(sd, "marketCap")
    ev = _g(ks, "enterpriseValue")
    officers = [
        {"name": o.get("name"), "title": o.get("title"), "age": o.get("age"), "pay": _num(o.get("totalPay"))}
        for o in (ap.get("companyOfficers") or [])[:8]
    ]
    holders = [
        {"holder": h.get("organization"), "pct": _pct(_g(h, "pctHeld")), "shares": _g(h, "position"),
         "value": _g(h, "value"), "reported": (h.get("reportDate") or {}).get("fmt") if isinstance(
            h.get("reportDate"), dict) else ts_to_dt(h.get("reportDate")).date().isoformat()
         if h.get("reportDate") else None}
        for h in ((s.get("institutionOwnership") or {}).get("ownershipList") or [])[:10]
    ]
    insiders = [
        {"name": h.get("name"), "relation": h.get("relation"), "shares": _g(h, "positionDirect"),
         "last_txn": h.get("transactionDescription")}
        for h in ((s.get("insiderHolders") or {}).get("holders") or [])[:10]
    ]
    rec = ((s.get("recommendationTrend") or {}).get("trend") or [{}])[0]
    earnings_dates = [ts_to_dt(_num(x)).date().isoformat() for x in ((ce.get("earnings") or {}).get(
        "earningsDate") or []) if _num(x)]
    eh = [
        {"quarter": (ts_to_dt(_g(e, "quarter")).date().isoformat() if _g(e, "quarter") else None),
         "eps_actual": _g(e, "epsActual"), "eps_estimate": _g(e, "epsEstimate"),
         "surprise_pct": _pct(_g(e, "surprisePercent"))}
        for e in (s.get("earningsHistory") or {}).get("history", [])
    ]
    trend = [
        {"period": t.get("period"), "end": t.get("endDate"),
         "eps_avg": _g(t, "earningsEstimate", "avg"), "eps_low": _g(t, "earningsEstimate", "low"),
         "eps_high": _g(t, "earningsEstimate", "high"), "eps_analysts": _g(t, "earningsEstimate", "numberOfAnalysts"),
         "rev_avg": _g(t, "revenueEstimate", "avg"), "rev_analysts": _g(t, "revenueEstimate", "numberOfAnalysts"),
         "growth": _pct(_g(t, "growth"))}
        for t in (s.get("earningsTrend") or {}).get("trend", [])
    ]
    data = {
        "symbol": symbol,
        "name": pr.get("longName") or pr.get("shortName"),
        "type": pr.get("quoteType"),
        "exchange": pr.get("exchangeName"),
        "currency": pr.get("currency"),
        "financial_currency": fd.get("financialCurrency"),
        "price": price,
        "change": _g(pr, "regularMarketChange"),
        "change_pct": _pct(_g(pr, "regularMarketChangePercent")),
        "market_time": _g(pr, "regularMarketTime"),
        "delay_minutes": _g(pr, "exchangeDataDelayedBy"),
        "market_state": pr.get("marketState"),
        "description": ap.get("longBusinessSummary"),
        "sector": ap.get("sector"),
        "industry": ap.get("industry"),
        "dcf_unsuited": dcf_unsuited(ap.get("industry")),
        "country": ap.get("country"),
        "city": ap.get("city"),
        "website": ap.get("website"),
        "employees": ap.get("fullTimeEmployees"),
        "officers": officers,
        "stats": {
            "market_cap": mcap,
            "enterprise_value": ev,
            "shares_outstanding": _g(ks, "sharesOutstanding"),
            "float_shares": _g(ks, "floatShares"),
            "beta": _g(sd, "beta") or _g(ks, "beta"),
            "high_52w": _g(sd, "fiftyTwoWeekHigh"),
            "low_52w": _g(sd, "fiftyTwoWeekLow"),
            "avg_volume": _g(sd, "averageVolume"),
            "volume": _g(sd, "volume"),
            "sma50": _g(sd, "fiftyDayAverage"),
            "sma200": _g(sd, "twoHundredDayAverage"),
        },
        "valuation": {
            "pe_ttm": _g(sd, "trailingPE"),
            "pe_forward": _g(sd, "forwardPE") or _g(ks, "forwardPE"),
            "peg": _g(ks, "pegRatio"),
            "price_to_book": _g(ks, "priceToBook"),
            "price_to_sales": _g(sd, "priceToSalesTrailing12Months"),
            "ev_to_ebitda": _g(ks, "enterpriseToEbitda"),
            "ev_to_revenue": _g(ks, "enterpriseToRevenue"),
            "fcf_yield": _pct(_div(_g(fd, "freeCashflow"), mcap)),
            "earnings_yield": _pct(_div(1, _g(sd, "trailingPE"))),
        },
        "fundamentals_ttm": {
            "revenue": _g(fd, "totalRevenue"),
            "ebitda": _g(fd, "ebitda"),
            "gross_profit": _g(fd, "grossProfits"),
            "net_income": _g(ks, "netIncomeToCommon"),
            "free_cash_flow": _g(fd, "freeCashflow"),
            "operating_cash_flow": _g(fd, "operatingCashflow"),
            "eps_ttm": _g(ks, "trailingEps"),
            "eps_forward": _g(ks, "forwardEps"),
            "total_cash": _g(fd, "totalCash"),
            "total_debt": _g(fd, "totalDebt"),
            "revenue_growth_yoy": _pct(_g(fd, "revenueGrowth")),
            "earnings_growth_yoy": _pct(_g(fd, "earningsGrowth")),
            "gross_margin": _pct(_g(fd, "grossMargins")),
            "ebitda_margin": _pct(_g(fd, "ebitdaMargins")),
            "operating_margin": _pct(_g(fd, "operatingMargins")),
            "net_margin": _pct(_g(fd, "profitMargins")),
            "roe": _pct(_g(fd, "returnOnEquity")),
            "roa": _pct(_g(fd, "returnOnAssets")),
            "debt_to_equity": (_g(fd, "debtToEquity") or 0) / 100 if _g(fd, "debtToEquity") is not None else None,
            "current_ratio": _g(fd, "currentRatio"),
        },
        "latest_annual": ratios_latest,
        "dividends": {
            "rate": _g(sd, "dividendRate"),
            "yield": _pct(_g(sd, "dividendYield")),
            "payout_ratio": _pct(_g(sd, "payoutRatio")),
            "ex_date": ts_to_dt(_g(sd, "exDividendDate")).date().isoformat() if _g(sd, "exDividendDate") else None,
            "five_year_avg_yield": _g(sd, "fiveYearAvgDividendYield"),
            "trailing_rate": _g(sd, "trailingAnnualDividendRate"),
        },
        "ownership": {
            "insiders_pct": _pct(_g(mh, "insidersPercentHeld")),
            "institutions_pct": _pct(_g(mh, "institutionsPercentHeld")),
            "institutions_count": _g(mh, "institutionsCount"),
            "top_institutions": holders,
            "insiders": insiders,
        },
        "analysts": {
            "target_mean": _g(fd, "targetMeanPrice"),
            "target_high": _g(fd, "targetHighPrice"),
            "target_low": _g(fd, "targetLowPrice"),
            "count": _g(fd, "numberOfAnalystOpinions"),
            "recommendation": fd.get("recommendationKey"),
            "distribution": {k: rec.get(k) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")},
            "earnings_trend": trend,
        },
        "earnings": {"next_dates": earnings_dates, "history": eh},
    }
    if refusal:
        return await _partial_profile(data, fund, refusal)
    from app.services.market import check_previous_close
    checked = await check_previous_close(data)
    data["change"], data["change_pct"] = checked["change"], checked["change_pct"]
    statement_cur = (fund or {}).get("currency") or data["financial_currency"]
    data["fx"] = await _statement_fx(statement_cur, data["currency"])
    data["dividends"]["per_share"] = dividend_per_share(data["dividends"]["rate"], data["dividends"]["trailing_rate"],
                                                        statement_cur, data["currency"])
    p = Provenance(**YAHOO, timeliness=Timeliness.DELAYED, as_of=ts_to_dt(data["market_time"]),
                   currency=data["currency"], delay_minutes=data["delay_minutes"],
                   note="Statistics as published by Yahoo Finance (data vendors: Morningstar/S&P/LSEG). "
                        "Analyst figures are third-party consensus, not forecasts by this terminal. "
                        "ROIC & CAGR computed by the terminal from annual statements.")
    apply_meta(p, meta)
    return envelope(data, p, [f"fundamentals: {fund_err}"] if fund_err else [])


PROFILE_ONLY = ["business description", "management", "shareholders", "analyst opinions", "earnings dates", "beta",
                "dividends", "trailing 12-month figures", "forward P/E and PEG"]
# share count reported in another class than the one quoted (1 Berkshire A = 1500 B)
OTHER_SHARE_CLASS = {"BRK-B"}


async def _statement_fx(statement_cur: str | None, price_cur: str | None) -> dict | None:
    """How to compare an amount of the statements with the price: 1 ``quote_currency`` = ``rate`` ``from``, and an
    amount per share in ``from`` x ``per_share`` = the same in ``price_currency`` (pence and cents included)."""
    from app.services.market import get_quotes
    from app.services.portfolio import _quote_ccy_adjust, fx_symbol

    if not statement_cur or not price_cur:
        return None
    major, unit = _quote_ccy_adjust(price_cur, 1.0)
    pair = fx_symbol(major, statement_cur)
    rate, as_of = 1.0, None
    if pair:
        try:
            q = (await get_quotes([pair]))[0].get(pair) or {}
        except UpstreamError:
            q = {}
        rate, as_of = q.get("price") or None, q.get("market_time")
    return {"from": statement_cur, "price_currency": price_cur, "quote_currency": major, "pair": pair, "rate": rate,
            "as_of": as_of, "per_share": 1 / rate / unit if rate else None}


async def _partial_profile(data: dict, fund: dict | None, refusal: UpstreamError) -> dict:
    """Company page without Yahoo's profile: price + ratios computed from the last annual statements."""
    from app.services.market import get_quotes
    from app.services.portfolio import _quote_ccy_adjust

    symbol = data["symbol"]
    qmap, qmeta = {}, {}
    try:
        qmap, qmeta = await get_quotes([symbol])
    except UpstreamError:
        pass
    q = qmap.get(symbol.upper()) or qmap.get(symbol) or {}
    if q.get("price") is None and not (fund and fund["periods"]):
        raise refusal
    for k in ("name", "type", "exchange", "currency", "price", "change", "change_pct", "market_time", "delay_minutes",
              "market_state", "price_source"):
        data[k] = q.get(k)
    st = data["stats"]
    for k, src in (("high_52w", "high_52w"), ("low_52w", "low_52w"), ("volume", "volume"), ("sma50", "sma50"),
                   ("sma200", "sma200"), ("avg_volume", "avg_volume_3m")):
        st[k] = q.get(src)
    cur, price = _quote_ccy_adjust(q.get("currency"), q.get("price"))
    st["market_cap"] = q.get("market_cap")
    la = data["latest_annual"]
    if fund and fund["periods"]:
        fcur = data["financial_currency"] = fund["currency"]
        adr = _us_listing(symbol) and (fund.get("foreign_issuer") or (cur and cur != fcur))
        if adr or symbol.upper() in OTHER_SHARE_CLASS:
            st["shares_note"] = ("US listing of a foreign company (ADR): the number of ordinary shares does not match "
                                 "this price" if adr else "share count published for another share class")
        else:
            st["shares_outstanding"], st["shares_date"] = await _latest_shares(symbol, fund)
            if st["market_cap"] is None and price is not None and st["shares_outstanding"]:
                st["market_cap"] = price * st["shares_outstanding"]
        data["fx"] = await _statement_fx(fcur, q.get("currency"))
        rate = (data["fx"] or {}).get("rate")  # quote currency -> statement currency
        mcap = st["market_cap"] * rate if st["market_cap"] and rate else None
        bal = {k: v.get(la["period"]) for k, v in fund["statements"]["balance"].items()}
        equity = bal.get("StockholdersEquity")
        ev = None
        if mcap is not None and la["net_debt"] is not None:
            total = bal.get("TotalEquityGrossMinorityInterest")
            ev = mcap + la["net_debt"] + (total - equity if total is not None and equity is not None else 0)
            st["enterprise_value"] = ev / rate

        def multiple(value: float | None, metric: float | None) -> float | None:
            return _div(value, metric) if metric and metric > 0 else None

        data["valuation"] |= {
            "basis": la["period"], "pe_fy": multiple(mcap, la["net_income"]),
            "price_to_book": multiple(mcap, equity), "price_to_sales": multiple(mcap, la["revenue"]),
            "ev_to_ebitda": multiple(ev, la["ebitda"]), "ev_to_revenue": multiple(ev, la["revenue"]),
            "fcf_yield": _pct(_div(la["fcf"], mcap)), "earnings_yield": _pct(_div(la["net_income"], mcap)),
        }
    data |= {"partial": True, "unavailable": PROFILE_ONLY, "dcf_unsuited": await _sec_dcf_unsuited(symbol)}
    p = Provenance(**YAHOO, timeliness=Timeliness.DELAYED, as_of=ts_to_dt(data["market_time"]),
                   currency=data["currency"], delay_minutes=data["delay_minutes"],
                   note="Partial page: Yahoo refuses company profiles. Ratios computed by the terminal from the latest "
                        "price and the last annual statements, not from trailing 12-month figures."
                        + _sources_note(fund))
    if qmeta:
        apply_meta(p, qmeta)
    if _uses_sec(fund):
        p.source += " + SEC EDGAR"
    if p.status == Status.OK:
        p.status = Status.PARTIAL
    return envelope(data, p, [f"company profile: {refusal}"])


# SEC activity codes: commercial and savings banks, insurers (without 6324 health plans and 6411 brokers)
BANK_INSURANCE_SIC = {6021, 6022, 6029, 6035, 6036, 6311, 6321, 6331, 6351, 6361, 6399}


async def _sec_dcf_unsuited(symbol: str) -> str | None:
    """Same as ``dcf_unsuited`` from the SEC's activity code, when Yahoo refuses the profile (US listings only)."""
    if not _us_listing(symbol):
        return None
    try:
        info = await _cik_for(symbol)
        sub = (await cached(f"sec:sub:{info['cik']}", 6 * 3600, lambda: sec.submissions(info["cik"])))[0]
        return sub["sic_description"] if int(sub["sic"]) in BANK_INSURANCE_SIC else None
    except Exception:  # unknown to the SEC, or SEC unavailable: the activity stays unknown
        return None


async def _latest_shares(symbol: str, fund: dict) -> tuple[float | None, str | None]:
    """Most recent year-end or quarter-end number of shares (Yahoo balance sheets)."""
    line = dict(fund["statements"]["balance"].get("OrdinarySharesNumber", {}))
    try:
        quarterly, _ = await _yahoo_fundamentals(symbol, "quarterly")
        line |= quarterly["statements"]["balance"].get("OrdinarySharesNumber", {})
    except Exception:  # the annual count remains
        pass
    return (line[max(line)], max(line)) if line else (None, None)


def _uses_sec(fund: dict | None) -> bool:
    return any("SEC EDGAR" in s for s in (fund or {}).get("line_sources", {}).values())


def _sources_note(fund: dict | None) -> str:
    src = (fund or {}).get("line_sources", {})
    return "".join(f" {line} = {origin}." for line, origin in src.items())


async def financials(symbol: str, freq: str) -> dict:
    fund, meta = await _fundamentals(symbol, freq)
    if not fund["periods"]:
        raise HTTPException(404, f"no financial statements available for {symbol} from Yahoo")
    data = {**fund, "ratios": compute_ratios(fund)}
    p = Provenance(**YAHOO, timeliness=Timeliness.HISTORICAL, frequency="A" if freq == "annual" else "Q",
                   currency=fund.get("currency"), unit=f"{fund.get('currency') or ''} (units, not thousands)",
                   note="Standardised statements (Yahoo/Morningstar taxonomy). Ratios computed by the terminal."
                        + _sources_note(fund))
    if _uses_sec(fund):
        p.source += " + SEC EDGAR"
    if fund["periods"]:
        from datetime import datetime, timezone

        p.as_of = datetime.fromisoformat(fund["periods"][-1]).replace(tzinfo=timezone.utc)
    return envelope(data, apply_meta(p, meta))


# ---------------------------------------------------------------------------- SEC EDGAR
async def _cik_for(symbol: str) -> dict | None:
    tmap, _ = await cached("sec:tickers", 24 * 3600, sec.ticker_map)
    return tmap.get(symbol.upper().replace("-", "."), tmap.get(symbol.upper()))


async def sec_filings(symbol: str) -> dict:
    info = await _cik_for(symbol)
    if not info:
        raise HTTPException(404, f"{symbol} is not an SEC registrant (EDGAR covers US-listed issuers)")
    sub, meta = await cached(f"sec:sub:{info['cik']}", 6 * 3600, lambda: sec.submissions(info["cik"]))
    keep = {"10-K", "10-Q", "8-K", "20-F", "6-K", "DEF 14A", "S-1", "10-K/A", "10-Q/A", "4", "SC 13G", "SC 13D"}
    sub = {**sub, "filings": [f for f in sub["filings"] if f["form"] in keep][:150]}
    p = Provenance(source="SEC EDGAR", source_id="sec", source_url=f"https://www.sec.gov/cgi-bin/browse-edgar?"
                   f"action=getcompany&CIK={info['cik']}", timeliness=Timeliness.HISTORICAL)
    return envelope(sub, apply_meta(p, meta))


async def _sec_extract(symbol: str, annual: bool) -> dict | None:
    info = await _cik_for(symbol)
    if not info:
        return None
    return (await cached(f"sec:facts:{info['cik']}:{annual}", 12 * 3600,
                         lambda: _facts_extract(info["cik"], annual)))[0]


async def sec_facts(symbol: str, annual: bool = True) -> dict:
    info = await _cik_for(symbol)
    if not info:
        raise HTTPException(404, f"{symbol} is not an SEC registrant")
    facts, meta = await cached(f"sec:facts:{info['cik']}:{annual}", 12 * 3600,
                               lambda: _facts_extract(info["cik"], annual))
    p = Provenance(source="SEC EDGAR XBRL (as reported)", source_id="sec",
                   source_url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{info['cik']:010d}.json",
                   timeliness=Timeliness.HISTORICAL, frequency="A" if annual else "Q", unit="USD (as reported)",
                   note="As-reported US-GAAP facts from 10-K/10-Q. Concept used for each line is listed; "
                        "definitions can differ from the standardised Yahoo statements.")
    return envelope({**facts, "cik": info["cik"], "name": info["name"]}, apply_meta(p, meta))


async def _facts_extract(cik: int, annual: bool) -> dict:
    raw = await sec.company_facts(cik)
    return sec.extract_facts(raw, annual)


# ---------------------------------------------------------------------------- peers
async def peers(symbol: str) -> dict:
    async def fetch():
        r = await get_http().get(f"{yahoo.Q2}/v6/finance/recommendationsbysymbol/{symbol}", "yahoo")
        res = (r.json().get("finance") or {}).get("result") or [{}]
        return [x["symbol"] for x in res[0].get("recommendedSymbols", [])]

    syms, _ = await cached(f"ypeers:{symbol}", 24 * 3600, fetch)
    allsyms = [symbol] + [s for s in syms if s != symbol][:8]
    from app.services.market import get_quotes

    qmap, qmeta = await get_quotes(allsyms)
    rows = []
    for s in allsyms:
        q = qmap.get(s) or {}
        rows.append({k: q.get(k) for k in ("symbol", "name", "price", "change_pct", "currency", "market_cap", "pe",
                                           "forward_pe", "pb", "dividend_yield", "eps_ttm", "exchange")}
                    | {"symbol": s, "is_subject": s == symbol})
    p = Provenance(**YAHOO, note="Peer set = Yahoo 'people also watch' similarity list (behavioural, not GICS). "
                                 "Use the screener for strict sector comps.")
    apply_meta(p, qmeta)
    return envelope(rows, p)


# ---------------------------------------------------------------------------- screener
SCREEN_FIELDS = {
    # api name -> (yahoo field, kind)
    "market_cap": ("intradaymarketcap", "num"),
    "pe": ("peratio.lasttwelvemonths", "num"),
    "ev_ebitda": ("lastclosetevebitda.lasttwelvemonths", "num"),
    "pb": ("pricebookvalue", "num"),
    "revenue_growth": ("totalrevenues1yrgrowth.lasttwelvemonths", "num"),
    "eps_growth": ("epsgrowth.lasttwelvemonths", "num"),
    "roe": ("returnonequity.lasttwelvemonths", "num"),
    "roic": ("returnontotalcapital.lasttwelvemonths", "num"),
    "debt_equity": ("totaldebtequity.lasttwelvemonths", "num"),
    "gross_margin": ("grossprofitmargin.lasttwelvemonths", "num"),
    "ebitda_margin": ("ebitdamargin.lasttwelvemonths", "num"),
    "net_margin": ("netincomemargin.lasttwelvemonths", "num"),
    "dividend_yield": ("forward_dividend_yield", "num"),
    "price": ("intradayprice", "num"),
    "change_pct": ("percentchange", "num"),
    "beta": ("beta", "num"),
}
REGIONS = ["us", "fr", "de", "gb", "it", "es", "nl", "ch", "se", "dk", "be", "jp", "hk", "cn", "ca", "au", "in", "br",
           "kr", "tw"]
SECTORS = ["Technology", "Financial Services", "Healthcare", "Consumer Cyclical", "Consumer Defensive", "Energy",
           "Industrials", "Basic Materials", "Utilities", "Real Estate", "Communication Services"]


def build_screen_query(f: dict) -> dict:
    """Translate a terminal filter spec into Yahoo's screener query tree (pure, unit-tested)."""
    ops: list[dict] = []
    regions = [r.lower() for r in f.get("regions") or [] if r.lower() in REGIONS]
    if regions:
        ops.append({"operator": "or", "operands": [{"operator": "eq", "operands": ["region", r]} for r in regions]})
    sectors = [s for s in f.get("sectors") or [] if s in SECTORS]
    if sectors:
        ops.append({"operator": "or", "operands": [{"operator": "eq", "operands": ["sector", s]} for s in sectors]})
    for name, rng in (f.get("ranges") or {}).items():
        if name not in SCREEN_FIELDS or not isinstance(rng, dict):
            continue
        field = SCREEN_FIELDS[name][0]
        lo, hi = rng.get("min"), rng.get("max")
        if lo is not None and hi is not None:
            ops.append({"operator": "btwn", "operands": [field, float(lo), float(hi)]})
        elif lo is not None:
            ops.append({"operator": "gt", "operands": [field, float(lo)]})
        elif hi is not None:
            ops.append({"operator": "lt", "operands": [field, float(hi)]})
    if not ops:
        ops.append({"operator": "gt", "operands": ["intradaymarketcap", 10_000_000_000]})
    return {"operator": "and", "operands": ops}


def _screen_row(q: dict) -> dict:
    return {
        "symbol": q.get("symbol"), "name": q.get("longName") or q.get("shortName"), "exchange": q.get("fullExchangeName"),
        "currency": q.get("currency"), "price": q.get("regularMarketPrice"),
        "change_pct": q.get("regularMarketChangePercent"), "market_cap": q.get("marketCap"),
        "pe": q.get("trailingPE"), "forward_pe": q.get("forwardPE"), "pb": q.get("priceToBook"),
        "dividend_yield": q.get("dividendYield"), "eps_ttm": q.get("epsTrailingTwelveMonths"),
        "high_52w": q.get("fiftyTwoWeekHigh"), "low_52w": q.get("fiftyTwoWeekLow"),
        "region": q.get("region"), "market": q.get("market"),
        "delay_minutes": q.get("exchangeDataDelayedBy"),
    }


async def screen(spec: dict) -> dict:
    query = build_screen_query(spec)
    sort = spec.get("sort") or "market_cap"
    sort_field = SCREEN_FIELDS.get(sort, ("intradaymarketcap",))[0]
    size = min(int(spec.get("size") or 100), 250)
    offset = max(int(spec.get("offset") or 0), 0)
    import json

    key = "yscr:" + json.dumps([query, sort_field, spec.get("order"), size, offset], sort_keys=True)
    res, meta = await cached(key, 10 * 60, lambda: yahoo.screener(query, size, offset, sort_field,
                                                                  "ASC" if spec.get("order") == "asc" else "DESC"))
    p = Provenance(**YAHOO, note="Yahoo equity screener; ratio fields are trailing-twelve-month values from "
                                 "Yahoo's data vendors. Filters on unavailable fields exclude the company.")
    return envelope({"total": res["total"], "rows": [_screen_row(q) for q in res["quotes"]], "query": query},
                    apply_meta(p, meta))


async def news_for(symbol: str) -> dict:
    res, meta = await cached(f"ynews:{symbol}", 10 * 60, lambda: yahoo.search(symbol, 1, 25))
    items = [
        {**n, "summary": "", "source": n["publisher"], "source_id": "yahoo", "category": "company", "region": None}
        for n in res["news"]
    ]
    p = Provenance(**YAHOO, note="Headlines and links only; articles open on the publisher's site.")
    return envelope(items, apply_meta(p, meta))


async def safe(coro) -> Any:
    try:
        return await coro
    except (UpstreamError, HTTPException) as exc:
        return {"data": None, "error": str(exc)}


async def snapshot(symbol: str) -> dict:
    """Small bundle used by the security panel header."""
    prof, fin = await asyncio.gather(safe(profile(symbol)), safe(financials(symbol, "annual")))
    return {"profile": prof, "financials": fin}


_ = Status  # re-export for type checkers
