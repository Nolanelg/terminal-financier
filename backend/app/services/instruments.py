"""Curated instrument universes used by the market monitors.

Only *identifiers and contract specifications* are curated here - every price is
fetched live. Contract specs are taken from the exchanges' public contract pages
(CME Group / ICE) and are shown in the UI next to the data so that futures are never
confused with spot prices.
"""
from __future__ import annotations

INDICES = [
    # symbol, name, region, country, note
    ("^GSPC", "S&P 500", "Americas", "US", None),
    ("^IXIC", "Nasdaq Composite", "Americas", "US", None),
    ("^NDX", "Nasdaq 100", "Americas", "US", None),
    ("^DJI", "Dow Jones Industrial Average", "Americas", "US", None),
    ("^RUT", "Russell 2000", "Americas", "US", None),
    ("^GSPTSE", "S&P/TSX Composite", "Americas", "CA", None),
    ("^BVSP", "Bovespa", "Americas", "BR", None),
    ("^FCHI", "CAC 40", "EMEA", "FR", None),
    ("^GDAXI", "DAX", "EMEA", "DE", "Total-return (performance) index"),
    ("^STOXX50E", "Euro Stoxx 50", "EMEA", "EU", None),
    ("^STOXX", "STOXX Europe 600", "EMEA", "EU", None),
    ("^FTSE", "FTSE 100", "EMEA", "GB", None),
    ("^AEX", "AEX", "EMEA", "NL", None),
    ("^IBEX", "IBEX 35", "EMEA", "ES", None),
    ("FTSEMIB.MI", "FTSE MIB", "EMEA", "IT", None),
    ("^SSMI", "SMI", "EMEA", "CH", None),
    ("^N225", "Nikkei 225", "Asia-Pacific", "JP", None),
    ("^HSI", "Hang Seng", "Asia-Pacific", "HK", None),
    ("000001.SS", "SSE Composite", "Asia-Pacific", "CN", None),
    ("^KS11", "KOSPI", "Asia-Pacific", "KR", None),
    ("^BSESN", "BSE Sensex", "Asia-Pacific", "IN", None),
    ("^AXJO", "S&P/ASX 200", "Asia-Pacific", "AU", None),
    ("URTH", "MSCI World (iShares URTH ETF proxy)", "Global", "WORLD",
     "MSCI index levels are licensed; shown via the iShares MSCI World ETF (USD) as a proxy, not the index itself"),
    ("^VIX", "CBOE Volatility Index", "Americas", "US", "Implied volatility, not a price index"),
]

US_YIELDS = [
    ("^IRX", "US 13-week T-bill", "%"),
    ("^FVX", "US 5Y Treasury", "%"),
    ("^TNX", "US 10Y Treasury", "%"),
    ("^TYX", "US 30Y Treasury", "%"),
]

FX = [
    ("EURUSD=X", "EUR/USD"), ("USDJPY=X", "USD/JPY"), ("GBPUSD=X", "GBP/USD"), ("EURGBP=X", "EUR/GBP"),
    ("USDCHF=X", "USD/CHF"), ("AUDUSD=X", "AUD/USD"), ("USDCAD=X", "USD/CAD"), ("NZDUSD=X", "NZD/USD"),
    ("EURJPY=X", "EUR/JPY"), ("EURCHF=X", "EUR/CHF"), ("USDCNY=X", "USD/CNY"), ("USDSEK=X", "USD/SEK"),
    ("USDNOK=X", "USD/NOK"), ("USDMXN=X", "USD/MXN"), ("USDINR=X", "USD/INR"), ("DX-Y.NYB", "US Dollar Index (DXY)"),
]
FX_MAJORS = ["USD", "EUR", "JPY", "GBP", "CHF", "CAD", "AUD", "CNY"]

COMMODITIES = [
    # symbol, name, group, exchange, unit, contract
    ("GC=F", "Gold", "Precious metals", "COMEX", "USD / troy oz", "GC front-month future, 100 troy oz"),
    ("SI=F", "Silver", "Precious metals", "COMEX", "USD / troy oz", "SI front-month future, 5,000 troy oz"),
    ("PL=F", "Platinum", "Precious metals", "NYMEX", "USD / troy oz", "PL front-month future, 50 troy oz"),
    ("PA=F", "Palladium", "Precious metals", "NYMEX", "USD / troy oz", "PA front-month future, 100 troy oz"),
    ("HG=F", "Copper", "Industrial metals", "COMEX", "USD / lb", "HG front-month future, 25,000 lb"),
    ("CL=F", "WTI Crude Oil", "Energy", "NYMEX", "USD / bbl", "CL front-month future, 1,000 bbl"),
    ("BZ=F", "Brent Crude Oil", "Energy", "ICE", "USD / bbl", "Brent front-month future, 1,000 bbl"),
    ("NG=F", "Natural Gas (Henry Hub)", "Energy", "NYMEX", "USD / MMBtu", "NG front-month future, 10,000 MMBtu"),
    ("RB=F", "RBOB Gasoline", "Energy", "NYMEX", "USD / gal", "RB front-month future, 42,000 gal"),
    ("HO=F", "Heating Oil (ULSD)", "Energy", "NYMEX", "USD / gal", "HO front-month future, 42,000 gal"),
    ("ZC=F", "Corn", "Agriculture", "CBOT", "US cents / bu", "ZC front-month future, 5,000 bu"),
    ("ZW=F", "Wheat (SRW)", "Agriculture", "CBOT", "US cents / bu", "ZW front-month future, 5,000 bu"),
    ("ZS=F", "Soybeans", "Agriculture", "CBOT", "US cents / bu", "ZS front-month future, 5,000 bu"),
    ("KC=F", "Coffee (Arabica)", "Softs", "ICE US", "US cents / lb", "KC front-month future, 37,500 lb"),
    ("SB=F", "Sugar No. 11", "Softs", "ICE US", "US cents / lb", "SB front-month future, 112,000 lb"),
    ("CC=F", "Cocoa", "Softs", "ICE US", "USD / metric ton", "CC front-month future, 10 metric tons"),
    ("LE=F", "Live Cattle", "Livestock", "CME", "US cents / lb", "LE front-month future, 40,000 lb"),
]

# Spot / physical reference prices from FRED (EIA data) - daily, published with a lag.
COMMODITY_SPOT_FRED = [
    ("DCOILWTICO", "WTI Cushing spot", "USD / bbl", "EIA via FRED"),
    ("DCOILBRENTEU", "Brent Europe spot", "USD / bbl", "EIA via FRED"),
    ("DHHNGSP", "Henry Hub natural gas spot", "USD / MMBtu", "EIA via FRED"),
]

CRYPTO_OVERVIEW = [("BTC-USD", "Bitcoin"), ("ETH-USD", "Ethereum"), ("SOL-USD", "Solana"), ("XRP-USD", "XRP")]

# US sector SPDR ETFs - used for the sector heatmap (live ETF prices, not index levels)
SECTORS_US = [
    ("XLK", "Technology"), ("XLF", "Financials"), ("XLV", "Health Care"), ("XLY", "Consumer Discretionary"),
    ("XLP", "Consumer Staples"), ("XLE", "Energy"), ("XLI", "Industrials"), ("XLB", "Materials"),
    ("XLU", "Utilities"), ("XLRE", "Real Estate"), ("XLC", "Communication Services"),
]

# Largest US companies (by market cap, used to seed the equity heatmap; caps fetched live)
MEGA_CAPS_US = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AVGO", "TSLA", "BRK-B", "LLY", "JPM", "V",
                "WMT", "XOM", "UNH", "MA", "ORCL", "COST", "HD", "PG", "JNJ", "NFLX", "ABBV", "BAC", "CRM", "KO",
                "AMD", "CVX", "MRK", "PEP"]
CAC40 = ["MC.PA", "OR.PA", "RMS.PA", "TTE.PA", "SAN.PA", "AIR.PA", "SU.PA", "AI.PA", "BNP.PA", "EL.PA", "CS.PA",
         "SAF.PA", "DG.PA", "KER.PA", "BN.PA", "RI.PA", "ACA.PA", "GLE.PA", "CAP.PA", "ORA.PA", "VIE.PA",
         "ENGI.PA", "STLAM.MI", "SGO.PA", "DSY.PA", "HO.PA", "ML.PA", "PUB.PA", "LR.PA", "RNO.PA"]

# Major UCITS / US ETFs for the ETF module. Identifiers & structural characteristics are from
# issuer factsheets/KIDs (see url). TER, AUM, holdings and performance are always fetched live.
ETF_REFERENCE = [
    # symbol, name, issuer, benchmark, isin, replication, distribution, domicile, url
    ("CSPX.L", "iShares Core S&P 500 UCITS ETF (Acc)", "iShares", "S&P 500", "IE00B5BMR087", "Physical",
     "Accumulating", "IE", "https://www.ishares.com/uk/individual/en/products/253743/"),
    ("IWDA.AS", "iShares Core MSCI World UCITS ETF (Acc)", "iShares", "MSCI World", "IE00B4L5Y983", "Physical (sampling)",
     "Accumulating", "IE", "https://www.ishares.com/uk/individual/en/products/251882/"),
    ("EUNL.DE", "iShares Core MSCI World UCITS ETF (Acc, XETRA)", "iShares", "MSCI World", "IE00B4L5Y983",
     "Physical (sampling)", "Accumulating", "IE", "https://www.ishares.com/de/privatanleger/de/produkte/251882/"),
    ("CW8.PA", "Amundi MSCI World UCITS ETF", "Amundi", "MSCI World", "LU1681043599", "Synthetic (swap)",
     "Accumulating", "LU", "https://www.amundietf.fr/"),
    ("EXSA.DE", "iShares STOXX Europe 600 UCITS ETF (DE)", "iShares", "STOXX Europe 600", "DE0002635307",
     "Physical", "Distributing", "DE", "https://www.ishares.com/de/privatanleger/de/produkte/251931/"),
    ("EIMI.L", "iShares Core MSCI EM IMI UCITS ETF (Acc)", "iShares", "MSCI Emerging Markets IMI", "IE00BKM4GZ66",
     "Physical (sampling)", "Accumulating", "IE", "https://www.ishares.com/uk/individual/en/products/264659/"),
    ("CNDX.L", "iShares Nasdaq 100 UCITS ETF (Acc)", "iShares", "Nasdaq 100", "IE00B53SZB19", "Physical",
     "Accumulating", "IE", "https://www.ishares.com/uk/individual/en/products/253741/"),
    ("SPY", "SPDR S&P 500 ETF Trust", "State Street", "S&P 500", "US78462F1030", "Physical (full)", "Distributing",
     "US", "https://www.ssga.com/us/en/intermediary/etfs/funds/spdr-sp-500-etf-trust-spy"),
    ("IVV", "iShares Core S&P 500 ETF", "iShares", "S&P 500", "US4642872000", "Physical", "Distributing", "US",
     "https://www.ishares.com/us/products/239726/"),
    ("VOO", "Vanguard S&P 500 ETF", "Vanguard", "S&P 500", "US9229083632", "Physical", "Distributing", "US",
     "https://investor.vanguard.com/investment-products/etfs/profile/voo"),
    ("VT", "Vanguard Total World Stock ETF", "Vanguard", "FTSE Global All Cap", "US9220427424", "Physical (sampling)",
     "Distributing", "US", "https://investor.vanguard.com/investment-products/etfs/profile/vt"),
    ("URTH", "iShares MSCI World ETF", "iShares", "MSCI World", "US4642863926", "Physical", "Distributing", "US",
     "https://www.ishares.com/us/products/239696/"),
    ("EEM", "iShares MSCI Emerging Markets ETF", "iShares", "MSCI Emerging Markets", "US4642872349", "Physical",
     "Distributing", "US", "https://www.ishares.com/us/products/239637/"),
    ("QQQ", "Invesco QQQ Trust", "Invesco", "Nasdaq 100", "US46090E1038", "Physical (full)", "Distributing", "US",
     "https://www.invesco.com/qqq-etf/"),
    ("AGG", "iShares Core US Aggregate Bond ETF", "iShares", "Bloomberg US Aggregate", "US4642872265",
     "Physical (sampling)", "Distributing", "US", "https://www.ishares.com/us/products/239458/"),
    ("TLT", "iShares 20+ Year Treasury Bond ETF", "iShares", "ICE US Treasury 20+ Year", "US4642874329", "Physical",
     "Distributing", "US", "https://www.ishares.com/us/products/239454/"),
    ("HYG", "iShares iBoxx $ High Yield Corporate Bond ETF", "iShares", "Markit iBoxx USD Liquid High Yield",
     "US4642885135", "Physical (sampling)", "Distributing", "US", "https://www.ishares.com/us/products/239565/"),
    ("GLD", "SPDR Gold Shares", "State Street", "LBMA Gold Price PM", "US78463V1070", "Physical (bullion)",
     "None (no income)", "US", "https://www.spdrgoldshares.com/"),
]
