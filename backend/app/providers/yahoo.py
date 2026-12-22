"""Yahoo Finance connector (unofficial public endpoints).

Endpoints used (all validated against the live service):
  /v8/finance/chart/{sym}                 OHLCV history + meta (no crumb)
  /v1/finance/search                      symbol search + headlines (no crumb)
  /v7/finance/quote                       batch quotes incl. exchange delay (crumb)
  /v10/finance/quoteSummary/{sym}         profile, statistics, holders, ETF data (crumb)
  /ws/fundamentals-timeseries/...         income / balance / cash-flow time series
  /v1/finance/screener                    equity screener (crumb, POST)
  /v1/finance/visualization               earnings & economic-event calendars (crumb, POST)

Yahoo's terms allow personal use only; quotes are delayed according to each exchange's
rules - ``exchangeDataDelayedBy`` is forwarded so the UI never shows delayed data as
real-time.
"""
from __future__ import annotations

import asyncio
import logging
import math
import time
from typing import Any
from urllib.parse import quote

from app.core.http import UpstreamError, get_http

log = logging.getLogger(__name__)
PID = "yahoo"
Q1 = "https://query1.finance.yahoo.com"
Q2 = "https://query2.finance.yahoo.com"


def _num(x: Any) -> float | None:
    """Yahoo returns either raw numbers or {"raw":..,"fmt":..} dicts."""
    if isinstance(x, dict):
        x = x.get("raw")
    if isinstance(x, (int, float)) and not (isinstance(x, float) and math.isnan(x)):
        return float(x)
    return None


class _Crumb:
    value: str | None = None
    fetched: float = 0.0
    lock: asyncio.Lock | None = None
    refused: UpstreamError | None = None  # Yahoo refused to open a session (HTTP 403 / 429)
    refused_at: float = 0.0


_crumb = _Crumb()
REFUSAL_PAUSE = 300  # seconds before asking again after a refusal


def refusal() -> str | None:
    """What is currently unavailable because Yahoo refuses the terminal, if anything (shown in /api/sources)."""
    if _crumb.refused is None:
        return None
    return (f"Yahoo refuses the terminal (HTTP {_crumb.refused.status}): ETF data, screener and calendars unavailable, "
            "company pages partial, prices taken from the price history.")


async def get_crumb(force: bool = False) -> str:
    if _crumb.lock is None:
        _crumb.lock = asyncio.Lock()
    async with _crumb.lock:
        if _crumb.value and not force and time.time() - _crumb.fetched < 3600 * 6:
            return _crumb.value
        if _crumb.refused and time.time() - _crumb.refused_at < REFUSAL_PAUSE:
            raise _crumb.refused
        http = get_http()
        try:  # sets the A3 consent cookie; the page itself answers 404, which is expected
            await http.get("https://fc.yahoo.com", PID, retries=0)
        except UpstreamError as exc:
            if exc.status not in (404,):
                raise
        try:
            r = await http.get(f"{Q1}/v1/test/getcrumb", PID)
        except UpstreamError as exc:
            if exc.status in (403, 429):
                _crumb.refused, _crumb.refused_at = exc, time.time()
            raise
        crumb = r.text.strip()
        if not crumb or "<" in crumb or " " in crumb:
            raise UpstreamError(PID, f"could not obtain crumb ({crumb[:40]!r})")
        _crumb.value, _crumb.fetched, _crumb.refused = crumb, time.time(), None
        return crumb


async def _get_json(url: str, params: dict | None = None, crumb: bool = False) -> Any:
    http = get_http()
    params = dict(params or {})
    for attempt in range(2):
        if crumb:
            params["crumb"] = await get_crumb(force=attempt > 0)
        try:
            r = await http.get(url, PID, params=params)
            return r.json()
        except UpstreamError as exc:
            if crumb and exc.status in (401, 403) and attempt == 0:
                continue
            raise
    raise UpstreamError(PID, "unreachable")


async def _post_json(url: str, body: dict, params: dict | None = None) -> Any:
    http = get_http()
    for attempt in range(2):
        p = dict(params or {})
        p["crumb"] = await get_crumb(force=attempt > 0)
        try:
            r = await http.post(url, PID, params=p, json=body)
            return r.json()
        except UpstreamError as exc:
            if exc.status in (401, 403) and attempt == 0:
                continue
            raise
    raise UpstreamError(PID, "unreachable")


# ----------------------------------------------------------------------------- chart
async def chart(symbol: str, range_: str = "1y", interval: str = "1d") -> dict:
    data = await _get_json(
        f"{Q1}/v8/finance/chart/{quote(symbol, safe='')}",
        {"range": range_, "interval": interval, "includePrePost": "false", "events": "div,splits"},
    )
    res = (data.get("chart") or {}).get("result")
    if not res:
        err = (data.get("chart") or {}).get("error") or {}
        raise UpstreamError(PID, f"no chart for {symbol}: {err.get('description', 'empty result')}")
    return parse_chart(res[0])


def parse_chart(r: dict) -> dict:
    meta = r.get("meta", {})
    ts = r.get("timestamp") or []
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    adj = ((r.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose")
    bars = []
    for i, t in enumerate(ts):
        c = (q.get("close") or [None] * len(ts))[i]
        if c is None:
            continue
        bars.append(
            {
                "t": int(t),
                "o": (q.get("open") or [None] * len(ts))[i],
                "h": (q.get("high") or [None] * len(ts))[i],
                "l": (q.get("low") or [None] * len(ts))[i],
                "c": c,
                "v": (q.get("volume") or [None] * len(ts))[i],
                "a": adj[i] if adj and i < len(adj) else None,
            }
        )
    divs = [
        {"t": int(v["date"]), "amount": v["amount"]}
        for v in ((r.get("events") or {}).get("dividends") or {}).values()
    ]
    return {
        "symbol": meta.get("symbol"),
        "currency": meta.get("currency"),
        "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
        "timezone": meta.get("exchangeTimezoneName"),
        "utc_offset": meta.get("gmtoffset"),
        "instrument_type": meta.get("instrumentType"),
        "name": meta.get("longName") or meta.get("shortName"),
        "price": meta.get("regularMarketPrice"),
        "previous_close": meta.get("chartPreviousClose") if meta.get("range") not in ("1d",) else meta.get("previousClose"),
        "market_time": meta.get("regularMarketTime"),
        "day_high": meta.get("regularMarketDayHigh"),
        "day_low": meta.get("regularMarketDayLow"),
        "fifty_two_week_high": meta.get("fiftyTwoWeekHigh"),
        "fifty_two_week_low": meta.get("fiftyTwoWeekLow"),
        "granularity": meta.get("dataGranularity"),
        "bars": sorted(bars, key=lambda b: b["t"]),
        "dividends": sorted(divs, key=lambda d: d["t"]),
    }


# ----------------------------------------------------------------------------- quotes
QUOTE_FIELDS = [
    "symbol", "shortName", "longName", "quoteType", "currency", "exchange", "fullExchangeName",
    "regularMarketPrice", "regularMarketChange", "regularMarketChangePercent", "regularMarketTime",
    "regularMarketPreviousClose", "regularMarketOpen", "regularMarketDayHigh", "regularMarketDayLow",
    "regularMarketVolume", "averageDailyVolume3Month", "marketCap", "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
    "trailingPE", "forwardPE", "priceToBook", "dividendYield", "trailingAnnualDividendYield", "epsTrailingTwelveMonths",
    "exchangeDataDelayedBy", "quoteSourceName", "marketState", "exchangeTimezoneName", "bid", "ask",
    "fiftyDayAverage", "twoHundredDayAverage",
]


def normalize_quote(q: dict) -> dict:
    delay = q.get("exchangeDataDelayedBy")
    src = q.get("quoteSourceName") or ""
    realtime = (delay == 0 and "real time" in src.lower())
    return {
        "symbol": q.get("symbol"),
        "name": q.get("longName") or q.get("shortName"),
        "short_name": q.get("shortName"),
        "type": q.get("quoteType"),
        "currency": q.get("currency"),
        "exchange": q.get("fullExchangeName") or q.get("exchange"),
        "price": q.get("regularMarketPrice"),
        "change": q.get("regularMarketChange"),
        "change_pct": q.get("regularMarketChangePercent"),
        "previous_close": q.get("regularMarketPreviousClose"),
        "open": q.get("regularMarketOpen"),
        "day_high": q.get("regularMarketDayHigh"),
        "day_low": q.get("regularMarketDayLow"),
        "volume": q.get("regularMarketVolume"),
        "avg_volume_3m": q.get("averageDailyVolume3Month"),
        "market_cap": q.get("marketCap"),
        "high_52w": q.get("fiftyTwoWeekHigh"),
        "low_52w": q.get("fiftyTwoWeekLow"),
        "pe": q.get("trailingPE"),
        "forward_pe": q.get("forwardPE"),
        "pb": q.get("priceToBook"),
        "dividend_yield": q.get("dividendYield") or (
            q["trailingAnnualDividendYield"] * 100 if q.get("trailingAnnualDividendYield") else None),
        "eps_ttm": q.get("epsTrailingTwelveMonths"),
        "sma50": q.get("fiftyDayAverage"),
        "sma200": q.get("twoHundredDayAverage"),
        "bid": q.get("bid"),
        "ask": q.get("ask"),
        "market_time": q.get("regularMarketTime"),
        "market_state": q.get("marketState"),
        "delay_minutes": delay,
        "quote_source": src,
        "realtime": realtime,
        "timezone": q.get("exchangeTimezoneName"),
    }


async def quotes(symbols: list[str]) -> list[dict]:
    out: list[dict] = []
    for i in range(0, len(symbols), 50):
        chunk = symbols[i : i + 50]
        data = await _get_json(f"{Q1}/v7/finance/quote", {"symbols": ",".join(chunk)}, crumb=True)
        out += [normalize_quote(q) for q in (data.get("quoteResponse") or {}).get("result", [])]
    return out


# ----------------------------------------------------------------------------- search
async def search(q: str, quotes_count: int = 10, news_count: int = 0) -> dict:
    data = await _get_json(
        f"{Q2}/v1/finance/search",
        {"q": q, "quotesCount": quotes_count, "newsCount": news_count, "enableFuzzyQuery": "false",
         "listsCount": 0},
    )
    items = [
        {
            "symbol": x.get("symbol"),
            "name": x.get("longname") or x.get("shortname"),
            "type": x.get("quoteType"),
            "exchange": x.get("exchDisp") or x.get("exchange"),
            "sector": x.get("sectorDisp") or x.get("sector"),
            "industry": x.get("industryDisp") or x.get("industry"),
        }
        for x in data.get("quotes", [])
        if x.get("symbol")
    ]
    news = [
        {
            "id": n.get("uuid"),
            "title": n.get("title"),
            "publisher": n.get("publisher"),
            "url": n.get("link"),
            "published": n.get("providerPublishTime"),
            "tickers": n.get("relatedTickers") or [],
        }
        for n in data.get("news", [])
    ]
    return {"quotes": items, "news": news}


# ----------------------------------------------------------------------------- summary
async def quote_summary(symbol: str, modules: list[str]) -> dict:
    data = await _get_json(
        f"{Q2}/v10/finance/quoteSummary/{quote(symbol, safe='')}",
        {"modules": ",".join(modules), "formatted": "false", "lang": "en-US", "region": "US"},
        crumb=True,
    )
    res = (data.get("quoteSummary") or {}).get("result")
    if not res:
        err = (data.get("quoteSummary") or {}).get("error") or {}
        raise UpstreamError(PID, f"no summary for {symbol}: {err.get('description', 'empty')}")
    return res[0]


# ----------------------------------------------------------------------------- fundamentals
INCOME_KEYS = [
    "TotalRevenue", "CostOfRevenue", "GrossProfit", "ResearchAndDevelopment", "SellingGeneralAndAdministration",
    "OperatingExpense", "OperatingIncome", "EBITDA", "NormalizedEBITDA", "EBIT", "InterestExpense",
    "PretaxIncome", "TaxProvision", "NetIncome", "NetIncomeCommonStockholders", "DilutedEPS", "BasicEPS",
    "DilutedAverageShares", "ReconciledDepreciation", "OperatingRevenue",
]
BALANCE_KEYS = [
    "TotalAssets", "CurrentAssets", "CashAndCashEquivalents", "CashCashEquivalentsAndShortTermInvestments",
    "Receivables", "Inventory", "NetPPE", "Goodwill", "OtherIntangibleAssets", "TotalLiabilitiesNetMinorityInterest",
    "CurrentLiabilities", "AccountsPayable", "TotalDebt", "LongTermDebt", "CurrentDebt", "NetDebt",
    "StockholdersEquity", "TotalEquityGrossMinorityInterest", "WorkingCapital", "InvestedCapital",
    "TangibleBookValue", "OrdinarySharesNumber",
]
CASHFLOW_KEYS = [
    "OperatingCashFlow", "CapitalExpenditure", "FreeCashFlow", "DepreciationAndAmortization",
    "ChangeInWorkingCapital", "StockBasedCompensation", "InvestingCashFlow", "FinancingCashFlow",
    "CashDividendsPaid", "RepurchaseOfCapitalStock", "IssuanceOfDebt", "RepaymentOfDebt", "EndCashPosition",
]


async def fundamentals(symbol: str, freq: str = "annual") -> dict:
    """Returns {statement: {line: {period: value}}} plus currency, for annual|quarterly.
    ``line_sources`` tells where a line comes from when it is not Yahoo's own line of that name."""
    prefix = "annual" if freq == "annual" else "quarterly"
    keys = INCOME_KEYS + BALANCE_KEYS + CASHFLOW_KEYS
    types = ",".join(prefix + k for k in keys)
    now = int(time.time())
    data = await _get_json(
        f"{Q1}/ws/fundamentals-timeseries/v1/finance/timeseries/{quote(symbol, safe='')}",
        {"type": types, "period1": now - 86400 * 365 * 12, "period2": now + 86400, "merge": "false"},
    )
    result = (data.get("timeseries") or {}).get("result") or []
    out: dict[str, dict[str, dict[str, float]]] = {"income": {}, "balance": {}, "cashflow": {}}
    currency = None
    for series in result:
        t = ((series.get("meta") or {}).get("type") or [None])[0]
        if not t or t not in series:
            continue
        key = t.removeprefix(prefix)
        stmt = "income" if key in INCOME_KEYS else "balance" if key in BALANCE_KEYS else "cashflow"
        for pt in series[t] or []:
            if not pt:
                continue
            v = _num(pt.get("reportedValue"))
            if v is None:
                continue
            currency = currency or pt.get("currencyCode")
            out[stmt].setdefault(key, {})[pt["asOfDate"]] = v
    periods = sorted({p for s in out.values() for line in s.values() for p in line})
    line_sources = {}
    inc = out["income"]
    if "TotalRevenue" not in inc:
        # Since late 2026 Yahoo lists TotalRevenue but returns it empty. Gross profit is defined as revenue minus
        # cost of revenue, so the sum gives it back (OperatingRevenue can differ, e.g. by excise taxes).
        cost, gross = inc.get("CostOfRevenue", {}), inc.get("GrossProfit", {})
        rebuilt = {p: cost[p] + gross[p] for p in periods if p in cost and p in gross}
        if rebuilt:
            inc["TotalRevenue"] = rebuilt
            line_sources["TotalRevenue"] = "Yahoo Finance: cost of revenue + gross profit"
    return {"symbol": symbol, "frequency": freq, "currency": currency, "periods": periods, "statements": out,
            "line_sources": line_sources}


# ----------------------------------------------------------------------------- screener
async def screener(query: dict, size: int = 50, offset: int = 0, sort_field: str = "intradaymarketcap",
                   sort_type: str = "DESC", quote_type: str = "EQUITY") -> dict:
    body = {"size": size, "offset": offset, "sortField": sort_field, "sortType": sort_type,
            "quoteType": quote_type, "query": query, "userId": "", "userIdType": "guid"}
    data = await _post_json(f"{Q1}/v1/finance/screener", body, {"lang": "en-US", "region": "US",
                                                                "formatted": "false"})
    res = ((data.get("finance") or {}).get("result") or [{}])[0]
    return {"total": res.get("total", 0), "quotes": res.get("quotes", [])}


# ----------------------------------------------------------------------------- calendars
async def visualization(entity: str, fields: list[str], query: dict, sort_field: str, sort_type: str = "ASC",
                        size: int = 250, offset: int = 0) -> list[dict]:
    body = {"sortType": sort_type, "entityIdType": entity, "sortField": sort_field, "includeFields": fields,
            "query": query, "offset": offset, "size": size}
    data = await _post_json(f"{Q1}/v1/finance/visualization", body, {"lang": "en-US", "region": "US"})
    res = ((data.get("finance") or {}).get("result") or [{}])[0]
    docs = res.get("documents") or []
    if not docs:
        return []
    cols = [c["id"] for c in docs[0].get("columns", [])]
    return [dict(zip(cols, row)) for row in docs[0].get("rows", [])]
