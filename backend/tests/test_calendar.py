"""Company results in the calendar. The rows are real answers of Yahoo's calendar (read in December 2026)."""
from datetime import date

import pytest

from app.providers import yahoo
from app.services import calendar as cal

FIELDS = ["ticker", "companyshortname", "eventname", "startdatetime", "startdatetimetype", "epsestimate", "epsactual",
          "epssurprisepct", "intradaymarketcap"]
RESULTS = [
    ["MU", "Micron Technology, Inc.", None, "2026-12-17T21:01:00.000Z", "TAS", 38.44, 39.93, 3.87, 859512684984.8284],
    ["ORCL", "Oracle Corporation", None, "2026-12-14T21:05:00.000Z", "TAS", 1.89, 2.04, 7.96, 376859220754.2496],
    ["NKE", "NIKE, Inc.", None, "2026-12-17T21:15:00.000Z", "TAS", 0.37, 0.37, -0.85, 49445932277.25085],
    ["CCL", "Carnival Corporation Ltd.", None, "2026-12-18T14:15:00.000Z", "TAS", 0.22, 0.24, 8.21, 40730850305.55725],
    ["UROY", "Uranium Royalty Corp.", "Q2 2027 Earnings Announcement", "2026-12-18T21:00:00.000Z", "AMC", -0.01, None,
     0.0, 937433870.1166925],
]
OCTOBER = [
    ["GOOGL", "Alphabet Inc.", None, "2026-10-28T20:01:33.000Z", "TAS", 3.01, 2.12, -29.54, 3601035585021.9727],
    ["GOOG", "Alphabet Inc.", None, "2026-10-28T20:01:33.000Z", "TAS", 2.98, 2.67, -10.53, 3555424950073.242],
    ["LIN.F", "Linde plc", None, "2026-10-29T09:30:00.000Z", "TAS", 2.63, 4.12, 56.8, 217789341955.57498],
    ["LIN.DE", "Linde plc", None, "2026-10-29T09:30:00.000Z", "TAS", 2.63, 4.12, 56.8, 216779366047.85004],
    ["LP1.F", "Leggett & Platt, Incorporated", "Q3 2026 Earnings Announcement", "2026-10-26T05:00:00.000Z", "BMO",
     0.3, None, 0.0, 1075774914.7201324],
    ["LP1.BE", "Leggett & Platt Inc", "Q3 2026 Earnings Announcement", "2026-10-26T05:00:00.000Z", "BMO",
     0.3, None, 0.0, None],
    ["AIR.PA", "Airbus SE", None, "2026-10-28T00:00:00.000Z", "TAS", 1.68, 1.66, -0.83, 165877477621.53217],
    ["TTE.PA", "TotalEnergies SE", None, "2026-10-29T07:45:00.000Z", "TAS", 3.97, 4.03, 1.53, 172010165114.59174],
    ["OR.PA", "L'Oréal S.A.", "H2 2026 Earnings Announcement", "2027-02-11T10:00:00.000Z", "TNS", None, None, None,
     243191624496.0],
    ["EARLY", None, None, "2027-02-11T06:00:00.000Z", "BMO", None, None, None, None],  # made up: exact time, no name
]


@pytest.fixture
def yahoo_calendar(monkeypatch):
    """Yahoo as it answers: results are in "sp_earnings", "earnings" is empty, a date alone is midnight in New York."""
    asked = []

    async def post(url, body, params=None):
        asked.append(body)
        keep = {"gte": lambda t, d: t >= d, "lte": lambda t, d: t <= d, "lt": lambda t, d: t < d}
        ops = [(keep[o["operator"]], o["operands"][1]) for o in body["query"]["operands"]
               if o["operands"][0] == "startdatetime"]
        dates = [(f, d if "T" in d else f"{d}T05:00:00.000Z") for f, d in ops]
        rows = [r for r in RESULTS + OCTOBER
                if body["entityIdType"] == "sp_earnings" and all(f(r[3], d) for f, d in dates)]
        return {"finance": {"result": [{"total": len(rows), "documents": [
            {"columns": [{"id": f} for f in FIELDS], "rows": rows}] if rows else []}], "error": None}}

    monkeypatch.setattr(yahoo, "_post_json", post)
    return asked


async def test_company_results_are_found(yahoo_calendar):
    rows = await cal.earnings(date(2026, 12, 14), date(2026, 12, 20), "fr")
    assert [r["symbol"] for r in rows] == ["MU", "ORCL", "NKE", "CCL", "UROY"]
    assert (rows[0]["eps_estimate"], rows[0]["eps_actual"], rows[0]["surprise_pct"]) == (38.44, 39.93, 3.87)
    assert {"operator": "eq", "operands": ["region", "fr"]} in yahoo_calendar[0]["query"]["operands"]


async def test_the_last_day_is_included(yahoo_calendar):
    assert [r["symbol"] for r in await cal.earnings(date(2026, 12, 17), date(2026, 12, 17))] == ["MU", "NKE"]
    two_days = await cal.earnings(date(2026, 12, 17), date(2026, 12, 18))
    assert [r["symbol"] for r in two_days] == ["MU", "NKE", "CCL", "UROY"]


async def test_an_exact_time_is_not_labelled_as_unknown(yahoo_calendar):
    rows = {r["symbol"]: r for r in await cal.earnings(date(2026, 12, 14), date(2026, 12, 20))}
    assert rows["MU"]["title"] == "Micron Technology, Inc."
    assert rows["MU"]["timing"] is None and rows["UROY"]["timing"] == "After close"


async def test_no_time_is_invented_when_yahoo_only_knows_the_day(yahoo_calendar):
    rows = {r["symbol"]: r for r in await cal.earnings(date(2026, 10, 26), date(2027, 2, 28))}
    assert [(rows[s]["timing"], rows[s]["all_day"]) for s in ("AIR.PA", "OR.PA", "TTE.PA")] == [
        ("Time not supplied", True), ("Time not supplied", True), (None, False)]
    assert rows["EARLY"]["title"] == "EARLY"  # no name either: the symbol


async def test_a_company_listed_on_several_exchanges_has_one_line(yahoo_calendar):
    symbols = [r["symbol"] for r in await cal.earnings(date(2026, 10, 26), date(2026, 11, 1), "de")]
    assert symbols.count("LIN.DE") == 1 and "LIN.F" not in symbols
    assert symbols.count("LP1.F") == 1 and "LP1.BE" not in symbols  # the name is not spelled the same everywhere
    assert {"GOOGL", "GOOG"} <= set(symbols)  # two kinds of shares, two different results


@pytest.mark.parametrize("estimate, actual, pct, shown", [
    (38.44, 39.93, 3.87, 3.87),        # Micron
    (3.01, 2.12, -29.54, -29.54),      # Alphabet: -29.57% from the rounded figures, same thing
    (30.00, 30.01, 0.03, 0.03),
    (-0.20, -0.34, -69.16, None),      # Boeing: a loss was expected
    (0.08, 2.51, 2972.97, None),       # Coinbase: close to zero
    (0.0, 0.05, 100.0, None),
    (2.00, 2.10, 50.0, None),          # does not match the figures
    (2.00, 2.10, -5.0, None),          # wrong direction
    (0.37, 0.37, -0.85, None),         # Nike: a fall next to two equal figures
    (-0.01, None, 0.0, None),          # not published yet
    (1.18, None, 0.0, None),
    (None, 1.20, 5.0, None),
    (1.18, 1.20, None, None),
])
def test_surprise_is_shown_only_when_it_matches_the_figures(estimate, actual, pct, shown):
    assert cal.shown_surprise(estimate, actual, pct) == shown


async def test_results_without_a_time_open_the_day(yahoo_calendar):
    env = await cal.calendar(date(2026, 10, 28), date(2026, 10, 29), {"earnings"})
    assert [e["symbol"] for e in env["data"]["events"]] == ["AIR.PA", "GOOGL", "GOOG", "TTE.PA", "LIN.DE"]
    env = await cal.calendar(date(2027, 2, 11), date(2027, 2, 11), {"earnings"})
    assert [e["symbol"] for e in env["data"]["events"]] == ["OR.PA", "EARLY"]


async def test_own_company_appears_once(yahoo_calendar, monkeypatch):
    def own(symbol, day):
        return {"type": "earnings", "time": f"{day}T21:00:00+00:00", "symbol": symbol, "title": symbol, "own": True}

    async def own_instruments():
        return [own("MU", "2026-12-16"), own("MU", "2026-12-18"), own("MC.PA", "2026-12-18"),
                {"type": "dividend", "time": "2026-12-18T00:00:00+00:00", "symbol": "MU", "title": "MU", "own": True}]

    monkeypatch.setattr(cal, "own_instruments", own_instruments)
    env = await cal.calendar(date(2026, 12, 14), date(2026, 12, 20), {"earnings", "own"})
    events = env["data"]["events"]
    mu = [e for e in events if e["symbol"] == "MU" and e["type"] == "earnings"]
    assert len(mu) == 1 and mu[0]["own"] and mu[0]["eps_actual"] == 39.93
    assert [e["symbol"] for e in events if e.get("own")].count("MC.PA") == 1
    assert sum(e["type"] == "dividend" for e in events) == 1
    assert not any(e.get("own") for e in events if e["symbol"] == "ORCL")
    assert "no consensus" in env["provenance"]["note"]
