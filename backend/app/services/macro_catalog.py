"""Curated catalogue of macroeconomic series (validated against the live APIs).

Each entry fully describes the series: provider + query, unit, frequency, transformation,
seasonal adjustment. The UI shows these definitions next to every chart so that series
with different definitions are never silently mixed (e.g. US GDP is q/q *annualised*,
euro-area GDP is q/q *not annualised*).
"""
from __future__ import annotations

from dataclasses import dataclass, field

COUNTRIES = {
    "US": "United States", "EA": "Euro area", "FR": "France", "DE": "Germany", "UK": "United Kingdom",
    "JP": "Japan", "CN": "China",
}
IMF_CODES = {"US": "USA", "EA": "EURO", "FR": "FRA", "DE": "DEU", "UK": "GBR", "JP": "JPN", "CN": "CHN"}

CATEGORIES = ["Growth", "Prices", "Labour", "Activity", "Trade", "Public finances", "Money & rates", "Sentiment"]


# Is a rise good (+1) or bad (-1) news for the economy? Used only to colour changes in the UI; indicators left out
# (policy rates, yields, money supply) have no obvious reading and stay neutral.
POLARITY = {
    "gdp_qoq": 1, "consumption_qoq": 1, "consumption_yoy": 1, "investment_qoq": 1, "investment_yoy": 1,
    "payrolls_chg": 1, "ind_prod_yoy": 1, "retail_yoy": 1, "housing_starts": 1, "trade_balance": 1,
    "deficit_gdp": 1, "esi": 1, "consumer_conf": 1,
    "cpi_yoy": -1, "core_cpi_yoy": -1, "pce_core_yoy": -1, "unemployment": -1, "jobless_claims": -1, "debt_gdp": -1,
}


@dataclass(frozen=True)
class Series:
    id: str
    country: str
    indicator: str  # canonical indicator key shared across countries
    name: str
    category: str
    provider: str  # fred | eurostat | ecb | boe | imf
    query: dict = field(default_factory=dict)
    unit: str = ""
    freq: str = "M"  # D W M Q A
    definition: str = ""


def _es(country: str, indicator: str, name: str, cat: str, dataset: str, filters: dict, unit: str, freq: str,
        definition: str, geo: str) -> Series:
    return Series(f"{country}.{indicator}", country, indicator, name, cat, "eurostat",
                  {"dataset": dataset, "filters": {**filters, "geo": geo}}, unit, freq, definition)


def _eurostat_block(country: str, geo: str) -> list[Series]:
    alt_geo = {"EA20": "EA20"}.get(geo, geo)
    return [
        _es(country, "gdp_qoq", "Real GDP growth (q/q)", "Growth", "namq_10_gdp",
            {"unit": "CLV_PCH_PRE", "s_adj": "SCA", "na_item": "B1GQ"}, "% q/q", "Q",
            "Chain-linked volumes, % change on previous quarter, seasonally & calendar adjusted (NOT annualised)",
            geo),
        _es(country, "consumption_qoq", "Household consumption (q/q)", "Growth", "namq_10_gdp",
            {"unit": "CLV_PCH_PRE", "s_adj": "SCA", "na_item": "P31_S14_S15"}, "% q/q", "Q",
            "Final consumption of households & NPISH, chain-linked volumes, SCA", geo),
        _es(country, "investment_qoq", "Gross fixed capital formation (q/q)", "Growth", "namq_10_gdp",
            {"unit": "CLV_PCH_PRE", "s_adj": "SCA", "na_item": "P51G"}, "% q/q", "Q",
            "GFCF, chain-linked volumes, SCA", geo),
        _es(country, "cpi_yoy", "HICP inflation (y/y)", "Prices", "prc_hicp_minr",
            {"unit": "RCH_A", "coicop18": "TOTAL"}, "% y/y", "M",
            "Harmonised index of consumer prices, all items, annual rate of change", alt_geo),
        _es(country, "core_cpi_yoy", "Core HICP (ex energy & food, y/y)", "Prices", "prc_hicp_minr",
            {"unit": "RCH_A", "coicop18": "TOT_X_NRG_FOOD"}, "% y/y", "M",
            "HICP excluding energy, food, alcohol & tobacco, annual rate", alt_geo),
        _es(country, "unemployment", "Unemployment rate", "Labour", "une_rt_m",
            {"s_adj": "SA", "age": "TOTAL", "sex": "T", "unit": "PC_ACT"}, "% of labour force", "M",
            "ILO definition, seasonally adjusted", geo),
        _es(country, "ind_prod_yoy", "Industrial production (y/y)", "Activity", "sts_inpr_m",
            {"nace_r2": "B-D", "s_adj": "CA", "unit": "PCH_SM", "indic_bt": "PRD"}, "% y/y", "M",
            "Industry excl. construction (NACE B-D), calendar adjusted, % change vs same month previous year", geo),
        _es(country, "retail_yoy", "Retail trade volume (y/y)", "Activity", "sts_trtu_m",
            {"nace_r2": "G47", "s_adj": "CA", "unit": "PCH_SM", "indic_bt": "VOL_SLS"}, "% y/y", "M",
            "Retail trade except motor vehicles, deflated turnover, calendar adjusted", geo),
        _es(country, "debt_gdp", "General government gross debt", "Public finances", "gov_10q_ggdebt",
            {"unit": "PC_GDP", "sector": "S13", "na_item": "GD"}, "% of GDP", "Q", "Maastricht debt, quarterly", geo),
        _es(country, "deficit_gdp", "General government balance", "Public finances", "gov_10dd_edpt1",
            {"unit": "PC_GDP", "sector": "S13", "na_item": "B9"}, "% of GDP", "A",
            "Net lending (+) / net borrowing (-), EDP notification", geo),
        _es(country, "esi", "Economic sentiment indicator", "Sentiment", "ei_bssi_m_r2",
            {"indic": "BS-ESI-I", "s_adj": "SA"}, "index (LTA=100)", "M", "European Commission ESI", geo),
        _es(country, "consumer_conf", "Consumer confidence", "Sentiment", "ei_bsco_m",
            {"indic": "BS-CSMCI", "s_adj": "SA", "unit": "BAL"}, "balance", "M",
            "European Commission consumer confidence indicator", geo),
    ]


def _fred(country: str, indicator: str, name: str, cat: str, sid: str, unit: str, freq: str, definition: str,
          transform: str | None = None) -> Series:
    return Series(f"{country}.{indicator}", country, indicator, name, cat, "fred",
                  {"id": sid, "transform": transform}, unit, freq, definition)


ECB_DFR = {"flow": "FM", "key": "D.U2.EUR.4F.KR.DFR.LEV"}

SERIES: list[Series] = [
    # ------------------------------------------------------------------ United States (FRED)
    _fred("US", "gdp_qoq", "Real GDP growth (q/q SAAR)", "Growth", "A191RL1Q225SBEA", "% q/q annualised", "Q",
          "BEA real GDP, % change from preceding period, seasonally adjusted ANNUAL rate"),
    _fred("US", "consumption_yoy", "Real personal consumption (y/y)", "Growth", "PCEC96", "% y/y", "M",
          "Real PCE, chained 2017 dollars", "pc1"),
    _fred("US", "investment_yoy", "Real private investment (y/y)", "Growth", "GPDIC1", "% y/y", "Q",
          "Real gross private domestic investment", "pc1"),
    _fred("US", "cpi_yoy", "CPI inflation (y/y)", "Prices", "CPIAUCSL", "% y/y", "M",
          "CPI-U all items, SA, % change from year ago (BLS)", "pc1"),
    _fred("US", "core_cpi_yoy", "Core CPI (y/y)", "Prices", "CPILFESL", "% y/y", "M",
          "CPI-U less food & energy, SA (BLS)", "pc1"),
    _fred("US", "pce_core_yoy", "Core PCE price index (y/y)", "Prices", "PCEPILFE", "% y/y", "M",
          "PCE excluding food & energy (BEA) - Fed's preferred gauge", "pc1"),
    _fred("US", "unemployment", "Unemployment rate", "Labour", "UNRATE", "% of labour force", "M", "U-3, SA (BLS)"),
    _fred("US", "payrolls_chg", "Nonfarm payrolls (m/m change)", "Labour", "PAYEMS", "thousands", "M",
          "All employees, total nonfarm, SA, change from previous month", "chg"),
    _fred("US", "jobless_claims", "Initial jobless claims", "Labour", "ICSA", "persons", "W", "SA weekly claims"),
    _fred("US", "ind_prod_yoy", "Industrial production (y/y)", "Activity", "INDPRO", "% y/y", "M",
          "Fed industrial production index, SA", "pc1"),
    _fred("US", "retail_yoy", "Retail sales (y/y, nominal)", "Activity", "RSAFS", "% y/y", "M",
          "Advance retail & food services sales, SA, nominal", "pc1"),
    _fred("US", "housing_starts", "Housing starts", "Activity", "HOUST", "thousands, SAAR", "M",
          "New privately-owned housing units started"),
    _fred("US", "trade_balance", "Trade balance (goods & services)", "Trade", "BOPGSTB", "USD millions", "M",
          "BOP basis, SA"),
    _fred("US", "debt_gdp", "Federal debt", "Public finances", "GFDEGDQ188S", "% of GDP", "Q",
          "Total public debt as % of GDP"),
    _fred("US", "deficit_gdp", "Federal surplus/deficit", "Public finances", "FYFSGDA188S", "% of GDP", "A",
          "Federal surplus or deficit as % of GDP (fiscal year)"),
    _fred("US", "policy_rate", "Fed funds target (upper bound)", "Money & rates", "DFEDTARU", "%", "D",
          "FOMC target range upper limit"),
    _fred("US", "m2_yoy", "M2 money stock (y/y)", "Money & rates", "M2SL", "% y/y", "M", "SA", "pc1"),
    _fred("US", "consumer_conf", "UMich consumer sentiment", "Sentiment", "UMCSENT", "index 1966Q1=100", "M",
          "University of Michigan survey"),
    # ------------------------------------------------------------------ Euro area / France / Germany (Eurostat)
    *_eurostat_block("EA", "EA20"),
    Series("EA.policy_rate", "EA", "policy_rate", "ECB deposit facility rate", "Money & rates", "ecb", ECB_DFR,
           "%", "D", "ECB key policy rate (DFR)"),
    Series("EA.m3_yoy", "EA", "m3_yoy", "M3 (y/y)", "Money & rates", "ecb",
           {"flow": "BSI", "key": "M.U2.Y.V.M30.X.I.U2.2300.Z01.A"}, "% y/y", "M", "Monetary aggregate M3, annual growth"),
    *_eurostat_block("FR", "FR"),
    Series("FR.policy_rate", "FR", "policy_rate", "ECB deposit facility rate", "Money & rates", "ecb", ECB_DFR, "%",
           "D", "Euro-area monetary policy (ECB)"),
    *_eurostat_block("DE", "DE"),
    Series("DE.policy_rate", "DE", "policy_rate", "ECB deposit facility rate", "Money & rates", "ecb", ECB_DFR, "%",
           "D", "Euro-area monetary policy (ECB)"),
    # ------------------------------------------------------------------ United Kingdom
    _fred("UK", "gdp_qoq", "Real GDP growth (q/q)", "Growth", "NGDPRSAXDCGBQ", "% q/q", "Q",
          "Real GDP, chained, SA, % change from previous quarter (ONS via FRED)", "pch"),
    _fred("UK", "cpi_yoy", "CPI inflation (y/y)", "Prices", "CPALTT01GBM659N", "% y/y", "M",
          "OECD MEI CPI all items, growth same period previous year (may be discontinued - check date)"),
    _fred("UK", "unemployment", "Unemployment rate", "Labour", "LRHUTTTTGBM156S", "% of labour force", "M",
          "OECD harmonised unemployment rate, SA"),
    Series("UK.policy_rate", "UK", "policy_rate", "Bank Rate", "Money & rates", "boe", {"code": "IUDBEDR"}, "%", "D",
           "Bank of England official Bank Rate"),
    _fred("UK", "gilt_10y", "10Y gilt yield (monthly avg)", "Money & rates", "IRLTLT01GBM156N", "%", "M",
          "OECD long-term government bond yield"),
    # ------------------------------------------------------------------ Japan
    _fred("JP", "gdp_qoq", "Real GDP growth (q/q)", "Growth", "JPNRGDPEXP", "% q/q", "Q",
          "Real GDP (expenditure approach), SA, % change from previous quarter", "pch"),
    _fred("JP", "unemployment", "Unemployment rate", "Labour", "LRHUTTTTJPM156S", "% of labour force", "M",
          "OECD harmonised unemployment rate, SA"),
    _fred("JP", "policy_rate", "Overnight call rate (proxy for BoJ policy rate)", "Money & rates", "IRSTCI01JPM156N",
          "%", "M", "OECD immediate interbank rate, monthly average - market rate, not the official target"),
    _fred("JP", "jgb_10y", "10Y JGB yield (monthly avg)", "Money & rates", "IRLTLT01JPM156N", "%", "M",
          "OECD long-term government bond yield"),
    # ------------------------------------------------------------------ China
    _fred("CN", "cpi_yoy", "CPI inflation (y/y)", "Prices", "CPALTT01CNM659N", "% y/y", "M",
          "OECD MEI CPI, growth same period previous year (may be discontinued - check date)"),
    _fred("CN", "policy_rate", "PBoC discount rate", "Money & rates", "INTDSRCNM193N", "%", "M",
          "IMF IFS discount rate (the PBoC steers mainly via the 7-day reverse repo and LPR, not covered by a free "
          "API here)"),
]

# IMF WEO annual indicators, available for all 7 economies (incl. IMF projections).
IMF_INDICATORS = {
    "NGDP_RPCH": ("Real GDP growth", "% y/y"),
    "PCPIPCH": ("Inflation, average consumer prices", "% y/y"),
    "LUR": ("Unemployment rate", "% of labour force"),
    "GGXWDG_NGDP": ("General government gross debt", "% of GDP"),
    "GGXCNL_NGDP": ("General government net lending/borrowing", "% of GDP"),
    "BCA_NGDPD": ("Current account balance", "% of GDP"),
}
for _c in COUNTRIES:
    for _code, (_n, _u) in IMF_INDICATORS.items():
        SERIES.append(Series(f"{_c}.imf_{_code}", _c, f"imf_{_code}", f"{_n} (IMF WEO, annual)", "IMF WEO (annual)",
                             "imf", {"indicator": _code, "country": IMF_CODES[_c]}, _u, "A",
                             "IMF World Economic Outlook; values after the latest actual year are IMF projections"))

BY_ID = {s.id: s for s in SERIES}
