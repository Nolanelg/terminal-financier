"""CFTC positions (COT): fields of the official API, calculations by hand, categories never mixed."""
from datetime import date, timedelta

import pytest

from app.analytics import cot as calc
from app.core.http import UpstreamError
from app.providers import cftc
from app.services import cot


def points(*rows):
    """(date, net, open interest)"""
    return [{"date": d, "net": n, "oi": oi} for d, n, oi in rows]


def tuesdays(n, end="2026-12-08"):
    last = date.fromisoformat(end)
    return [(last - timedelta(days=7 * i)).isoformat() for i in range(n)][::-1]


# ------------------------------------------------------------------ calculations, checked by hand
def test_share_change_and_rank_by_hand():
    days = tuesdays(160)
    nets = [0] * 160
    nets[100], nets[120], nets[158], nets[159] = -400, 600, 50, 100
    r = calc.summary(points(*[(d, n, 2000) for d, n in zip(days, nets)]))
    assert (r["net"], r["net_pct_oi"]) == (100, pytest.approx(5))  # 100 / 2000
    assert (r["change_1w"], r["change_from"]) == (50, "2026-12-01")
    assert r["rank_3y"] == pytest.approx(50)  # (100 - -400) / (600 - -400)
    assert (r["low_3y"], r["high_3y"]) == ({"date": days[100], "net": -400}, {"date": days[120], "net": 600})


def test_rank_ignores_what_is_older_than_three_years():
    days = tuesdays(170)  # the first reports are more than three years old
    nets = [-10_000] * 5 + [0] * 164 + [30]
    nets[80] = 60
    r = calc.summary(points(*[(d, n, 1000) for d, n in zip(days, nets)]))
    assert r["rank_3y"] == pytest.approx(50)
    assert r["low_3y"]["net"] == 0


def test_no_rank_on_less_than_three_years():
    r = calc.summary(points(*[(d, i, 1000) for i, d in enumerate(tuesdays(100))]))
    assert r["rank_3y"] is None and r["low_3y"] is None and r["net"] == 99


def test_no_rank_when_many_reports_are_missing_in_between():
    days = tuesdays(160)
    assert calc.summary(points(*[(d, i, 1000) for i, d in enumerate(days) if not 40 <= i < 80]))["rank_3y"] is None


def test_no_rank_when_many_reports_only_cover_eighteen_months():
    last = date(2026, 12, 23)
    days = sorted((last - timedelta(days=7 * (i // 2) + 5 * (i % 2))).isoformat() for i in range(160))  # two a week
    assert calc.summary(points(*[(d, i, 1000) for i, d in enumerate(days)]))["rank_3y"] is None


def test_no_rank_when_the_position_never_moved():
    assert calc.summary(points(*[(d, 7, 1000) for d in tuesdays(160)]))["rank_3y"] is None


@pytest.mark.parametrize("dates,ref", [
    (["2026-12-14", "2026-12-16", "2026-12-21"], "2026-12-14"),  # two reports a week: not the previous one (16th)
    (["2026-12-14", "2026-12-16", "2026-12-21", "2026-12-23"], "2026-12-16"),
    (["2026-12-01", "2026-12-08", "2026-12-14"], "2026-12-08"),  # Monday after a Tuesday: 6 days
    (["2026-12-08", "2026-12-14", "2026-12-16"], "2026-12-08"),  # 8 days rather than 2
    (["2026-11-24", "2026-12-08"], None),  # a report is missing: 14 days is not a week
    (["2026-12-08"], None),
])
def test_one_week_change_compares_with_the_report_closest_to_seven_days_before(dates, ref):
    r = calc.summary(points(*[(d, 10 * (i + 1), 100) for i, d in enumerate(dates)]))
    assert r["change_from"] == ref
    assert r["change_1w"] == (None if ref is None else 10 * (len(dates) - 1 - dates.index(ref)))


def test_share_without_open_interest_is_missing():
    assert calc.summary(points(("2026-12-08", 10, 0)))["net_pct_oi"] is None
    assert calc.summary(points(("2026-12-08", 10, None)))["net_pct_oi"] is None


# ------------------------------------------------------------------ official API
def row(code, day, *, unit="(X $50)", oi=1000, **fields):
    """Like the API: numbers are strings, and an empty field is absent."""
    r = {"cftc_contract_market_code": code, "market_and_exchange_names": f"NAME {code}", "contract_units": unit,
         "report_date_as_yyyy_mm_dd": f"{day}T00:00:00.000", "open_interest_all": str(oi)}
    return r | {k: str(v) for k, v in fields.items()}


FIN = dict(lev_money_positions_long=100, lev_money_positions_short=300, asset_mgr_positions_long=500, asset_mgr_positions_short=100)
COM = dict(m_money_positions_long_all=70, m_money_positions_short_all=20)


class Http:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    async def get(self, url, provider, params=None, **kw):
        self.calls.append((url, provider, params))
        for part, a in self.answers.items():
            if part in url:
                if isinstance(a, Exception):
                    raise a

                class R:
                    def json(self):
                        return a
                return R()
        raise AssertionError(url)


async def test_api_is_asked_the_official_fields_and_only_futures(monkeypatch):
    http = Http({"gpe5-46if": [row("043602", "2026-12-21", **FIN)], "72hh-3qpy": [row("088691", "2026-12-21", **COM)]})
    monkeypatch.setattr(cftc, "get_http", lambda: http)
    fin = await cftc.reports("tff", ["043602", "13874+"], "2023-11-01")
    com = await cftc.reports("disagg", ["088691"], "2023-11-01")
    (u1, p1, q1), (u2, _, q2) = http.calls
    assert (u1, u2, p1) == ("https://publicreporting.cftc.gov/resource/gpe5-46if.json", "https://publicreporting.cftc.gov/resource/72hh-3qpy.json", "cftc")
    assert "'043602','13874+'" in q1["$where"] and "2023-11-01" in q1["$where"] and "futonly_or_combined='FutOnly'" in q1["$where"]
    assert "lev_money_positions_long" in q1["$select"] and "asset_mgr_positions_short" in q1["$select"] and "m_money" not in q1["$select"]
    assert "m_money_positions_long_all" in q2["$select"] and "lev_money" not in q2["$select"]
    assert fin["043602"] == [{"date": "2026-12-21", "name": "NAME 043602", "unit": "(X $50)", "oi": 1000.0, "net": {"lev": -200.0, "am": 400.0},
                              "long": {"lev": 100.0, "am": 500.0}, "short": {"lev": 300.0, "am": 100.0}}]
    assert com["088691"][0]["net"] == {"mm": 50.0}


async def test_missing_figure_is_missing_not_zero(monkeypatch):
    part = {k: v for k, v in FIN.items() if k != "lev_money_positions_short"}
    monkeypatch.setattr(cftc, "get_http", lambda: Http({"gpe5": [row("043602", "2026-12-21", **part)]}))
    assert (await cftc.reports("tff", ["043602"], "2023-11-01"))["043602"][0]["net"] == {"am": 400.0}


async def test_empty_or_unexpected_answer_is_an_error(monkeypatch):
    for answer in ([], [{"message": "x"}], {"error": True}):
        monkeypatch.setattr(cftc, "get_http", lambda a=answer: Http({"gpe5": a}))
        with pytest.raises(UpstreamError):
            await cftc.reports("tff", ["043602"], "2023-11-01")


# ------------------------------------------------------------------ panel
def world(monkeypatch, *, days, fin=None, com=None, now="2026-12-25", units=None):
    codes_fin, codes_com = ["13874+", "20974+", "043602", "099741", "097741", "133741"], ["088691", "067651"]
    unit = units or {}
    answers = {"gpe5-46if": fin if fin is not None else [row(c, d, unit=unit.get(d, "(X $50)"), **FIN) for c in codes_fin for d in days],
               "72hh-3qpy": com if com is not None else [row(c, d, **COM) for c in codes_com for d in days]}
    monkeypatch.setattr(cftc, "get_http", lambda: Http(answers))
    monkeypatch.setattr(cot, "_today", lambda: date.fromisoformat(now))


DAYS = tuesdays(165) + ["2026-12-14", "2026-12-16", "2026-12-21"]


async def test_eight_markets_each_category_on_its_own_line(monkeypatch):
    world(monkeypatch, days=DAYS)
    env = await cot.report()
    rows = env["data"]["rows"]
    assert [(r["market"], r["category"]) for r in rows] == [
        (m, c) for m in ("S&P 500", "Nasdaq 100", "US 10Y Treasury", "Euro", "Japanese yen") for c in ("Leveraged funds", "Asset managers")
    ] + [("Gold", "Managed money"), ("WTI crude oil", "Managed money"), ("Bitcoin", "Leveraged funds"), ("Bitcoin", "Asset managers")]
    assert [r["net"] for r in rows[:2]] == [-200, 400] and rows[10]["net"] == 50  # never added together
    assert rows[0]["net_pct_oi"] == pytest.approx(-20) and rows[1]["net_pct_oi"] == pytest.approx(40)
    assert rows[0]["change_from"] == "2026-12-14" and rows[0]["date"] == "2026-12-21" and rows[0]["contract"] == "NAME 13874+"
    assert rows[0]["history"][-1] == ["2026-12-21", -200, pytest.approx(-20)]
    assert rows[0]["history"][0][0] >= "2023-12-21"  # three years on the chart
    p = env["provenance"]
    assert env["data"]["last"] == "2026-12-21" and p["as_of"].startswith("2026-12-21") and p["status"] == "ok"
    assert "CFTC" in p["source"] and p["source_url"].startswith("https://publicreporting.cftc.gov")


async def test_reports_in_another_contract_unit_are_not_compared(monkeypatch):
    # the S&P 500 total went from $250 to $50 a point in May 2023: five times more contracts for the same position
    units = {d: "(X $250)" for d in DAYS if d < "2025-01-01"}
    world(monkeypatch, days=DAYS, units=units)
    r = (await cot.report())["data"]["rows"][0]
    assert r["history"][0][0] >= "2025-01-01" and r["rank_3y"] is None and r["net"] == -200


async def test_one_source_down_leaves_the_other_and_says_it(monkeypatch):
    world(monkeypatch, days=DAYS, com=UpstreamError("cftc", "HTTP 503"))
    env = await cot.report()
    assert len(env["data"]["rows"]) == 12
    assert env["data"]["missing"] == ["Gold", "WTI crude oil"]
    assert env["provenance"]["status"] == "partial" and any("503" in e for e in env["errors"])


async def test_a_category_missing_from_the_latest_report_is_named_not_replaced_by_an_older_one(monkeypatch):
    def fields(d):
        return {k: v for k, v in FIN.items() if not (d == DAYS[-1] and k == "asset_mgr_positions_long")}

    fin = [row(c, d, **(fields(d) if c == "099741" else FIN)) for c in ("13874+", "20974+", "043602", "099741", "097741", "133741") for d in DAYS]
    world(monkeypatch, days=DAYS, fin=fin)
    env = await cot.report()
    assert [r["category"] for r in env["data"]["rows"] if r["market"] == "Euro"] == ["Leveraged funds"]
    assert env["data"]["missing"] == ["Euro (Asset managers)"] and env["provenance"]["status"] == "partial"


async def test_a_market_that_stopped_is_flagged(monkeypatch):
    fin = [row(c, d, **FIN) for c in ("13874+", "20974+", "043602", "099741", "097741") for d in DAYS] + [row("133741", d, **FIN) for d in DAYS[:-6]]
    world(monkeypatch, days=DAYS, fin=fin)
    d = (await cot.report())["data"]
    assert [r["late"] for r in d["rows"] if r["market"] == "Bitcoin"] == [True, True]
    assert not any(r["late"] for r in d["rows"] if r["market"] != "Bitcoin")


async def test_reports_that_stopped_being_published_are_stale(monkeypatch):
    world(monkeypatch, days=DAYS, now="2027-01-03")  # 13 days without a new report
    env = await cot.report()
    assert env["provenance"]["status"] == "stale" and env["data"]["age_days"] == 13


async def test_everything_down_is_an_error(monkeypatch):
    from fastapi import HTTPException

    world(monkeypatch, days=DAYS, fin=UpstreamError("cftc", "HTTP 503"), com=UpstreamError("cftc", "HTTP 503"))
    with pytest.raises(HTTPException) as e:
        await cot.report()
    assert e.value.status_code == 503 and "CFTC" in e.value.detail["source"]


def test_source_is_listed_with_its_terms_and_route_exists():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    s = next(x for x in client.get("/api/sources").json() if x["id"] == "cftc")
    assert "public domain" in s["terms"].lower() and "no key" in s["limits"].lower()
    assert client.get("/api/cot").status_code == 503  # tests are offline
