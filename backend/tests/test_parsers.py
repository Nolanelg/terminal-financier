from datetime import date
from pathlib import Path

import pytest

from app.providers import cbsites, news, sec, stats, yahoo
from app.services import macro

FIX = Path(__file__).parent / "fixtures"


def test_yahoo_parse_chart_drops_null_closes():
    raw = {"meta": {"symbol": "^GSPC", "currency": "USD", "regularMarketPrice": 3, "chartPreviousClose": 1},
           "timestamp": [1, 2, 3],
           "indicators": {"quote": [{"close": [1, None, 3], "open": [1, None, 3], "high": [1, None, 3],
                                     "low": [1, None, 3], "volume": [10, None, 30]}]}}
    out = yahoo.parse_chart(raw)
    assert [b["c"] for b in out["bars"]] == [1, 3]
    assert out["price"] == 3 and out["currency"] == "USD"


def test_yahoo_num_and_quote_normalization():
    assert yahoo._num({"raw": 1.5, "fmt": "1.50"}) == 1.5
    assert yahoo._num({}) is None
    q = yahoo.normalize_quote({"symbol": "AAPL", "regularMarketPrice": 10, "exchangeDataDelayedBy": 15,
                               "quoteSourceName": "Delayed Quote"})
    assert q["delay_minutes"] == 15 and q["realtime"] is False
    q = yahoo.normalize_quote({"symbol": "AAPL", "exchangeDataDelayedBy": 0, "quoteSourceName": "Nasdaq Real Time Price"})
    assert q["realtime"] is True


def test_period_to_date():
    assert stats._period_to_date("2024") == "2024-01-01"
    assert stats._period_to_date("2024-Q3") == "2024-07-01"
    assert stats._period_to_date("2024-07") == "2024-07-01"
    assert stats._period_to_date("2024-07-15") == "2024-07-15"


def test_jsonstat_parse_and_ambiguity_guard():
    d = {"id": ["freq", "geo", "time"], "size": [1, 1, 3],
         "dimension": {"time": {"category": {"index": {"2024-01": 0, "2024-02": 1, "2024-03": 2}}}},
         "value": {"0": 1.0, "2": 3.0}}
    assert stats.parse_jsonstat(d) == [{"date": "2024-01-01", "value": 1.0}, {"date": "2024-03-01", "value": 3.0}]
    d["size"] = [1, 2, 3]
    with pytest.raises(Exception):
        stats.parse_jsonstat(d)


def test_treasury_and_boe_csv():
    t = stats.parse_treasury_csv('Date,"1 Mo","10 Yr"\n11/25/2026,4.27,4.85\n11/24/2026,4.26,N/A\n')
    assert t[0]["date"] == "2026-11-24" and t[0]["curve"] == {"1 Mo": 4.26}
    assert t[1]["curve"]["10 Yr"] == 4.85
    b = stats.parse_boe_csv("DATE,IUDBEDR\n01 Oct 2026,3.75\n02 Oct 2026,4\n")
    assert b["IUDBEDR"][-1] == {"date": "2026-10-02", "value": 4.0}


def test_fomc_calendar_fixture():
    m = cbsites.parse_fomc((FIX / "fomc_calendar.html").read_text())
    y2026 = [x for x in m if x["start"].startswith("2026")]
    assert len(y2026) == 8
    assert y2026[0]["start"] == "2026-01-27" and y2026[0]["end"] == "2026-01-28"
    assert sum(1 for x in y2026 if x["sep"]) == 4


def test_ecb_calendar_fixture():
    m = cbsites.parse_ecb((FIX / "ecb_calendar.html").read_text(encoding="utf-8"))
    assert m and all(x["bank"] == "ECB" for x in m)
    assert all("Day 1" not in x["detail"] for x in m)
    assert any(x["start"] == "2026-12-17" for x in m)


def test_rss_parse():
    xml = """<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
    <item><title>Fed holds rates &amp; signals patience</title><link>https://x.test/a</link>
    <description>&lt;p&gt;The FOMC kept the range...&lt;/p&gt;</description>
    <pubDate>Tue, 24 Nov 2026 19:00:00 GMT</pubDate></item>
    <item><title></title><link>https://x.test/b</link></item></channel></rss>"""
    items = news.parse_feed(news.FEEDS_BY_ID["fed_press"], xml)
    assert len(items) == 1
    assert items[0]["title"] == "Fed holds rates & signals patience"
    assert items[0]["summary"] == "The FOMC kept the range..."
    import calendar
    from datetime import datetime

    assert items[0]["published"] == calendar.timegm(datetime(2026, 11, 24, 19, 0).timetuple())


def test_sec_extract_prefers_most_recent_concept():
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [{"form": "10-K", "fp": "FY", "start": "2016-10-01", "end": "2017-09-30",
                                        "val": 1}]}},
        "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
            {"form": "10-K", "fp": "FY", "start": "2024-10-01", "end": "2025-09-30", "val": 5},
            {"form": "10-Q", "fp": "Q1", "start": "2025-10-01", "end": "2025-12-31", "val": 2}]}},
    }}}
    a = sec.extract_facts(facts, annual=True)
    assert a["lines"]["Revenue"] == {"2025-09-30": 5.0}
    assert a["concepts"]["Revenue"].startswith("RevenueFromContract")
    q = sec.extract_facts(facts, annual=False)
    assert q["lines"]["Revenue"] == {"2025-12-31": 2.0}


def test_macro_staleness_uses_period_end():
    today = date(2026, 11, 27)
    assert macro.staleness("2026-07-01", "Q", today)[0] is False  # Q3 ends Sep 30
    assert macro.staleness("2025-01-01", "A", today)[0] is False  # FY2025 ends Dec 31 2025
    assert macro.staleness("2025-03-01", "M", today)[0] is True
    assert macro.staleness("2026-11-20", "D", today) == (False, 7)
    assert macro.staleness(None, "M", today)[0] is True


def test_treasury_new_archive_format():
    text = ("Date,20 YR,30 YR,Extrapolation Factor,6 WEEKS BANK DISCOUNT,1 Mo,1.5 Mo,2 Mo,3 Mo,10 Yr,30 Yr\n"
            "11/30/2026,N/A,N/A,N/A,N/A,4.27,4.27,4.30,4.34,4.85,5.24\n")
    rows = stats.parse_treasury_csv(text)
    assert rows == [{"date": "2026-11-30", "curve": {"1 Mo": 4.27, "1.5 Month": 4.27, "2 Mo": 4.30, "3 Mo": 4.34,
                                                       "10 Yr": 4.85, "30 Yr": 5.24}}]
