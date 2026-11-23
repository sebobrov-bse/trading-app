"""Liquid MOEX tickers for grid testing.

Selection criteria:
- Liquidity: high average daily volume (> 100M RUB/day).
- Volatility: ATR% >= 1.5% (enough for intraday strategies).
- Sector diversity: banks, oil, metals, telecom, retail, tech.
- History: available on MOEX ISS for 2024 (YDEX — recent IPO, may
  have fewer bars; AFLT — liquid but lower than others).

20 tickers, 6 sectors:
- Banks:        SBER, VTBR, T
- Oil & gas:    GAZP, LKOH, ROSN, NVTK, TATN, SNGS
- Metals:       GMKN, PLZL, CHMF, NLMK, MAGN, ALRS
- Telecom:      MTSS
- Retail:       MGNT
- Tech:         YDEX (short but liquid)
- Financial:    MOEX
- Aerospace:    AFLT
"""

MOEX_UNIVERSE: list[str] = [
    # Banks / financial
    "SBER",
    "VTBR",
    "T",
    "MOEX",
    # Oil & gas
    "GAZP",
    "LKOH",
    "ROSN",
    "NVTK",
    "TATN",
    "SNGS",
    # Metals & mining
    "GMKN",
    "PLZL",
    "CHMF",
    "NLMK",
    "MAGN",
    "ALRS",
    # Telecom
    "MTSS",
    # Retail
    "MGNT",
    # Tech (short history — loaded but may have fewer bars)
    "YDEX",
    # Aerospace
    "AFLT",
]

# Subset for quick tests (no short-history tickers).
QUICK_TEST_UNIVERSE: list[str] = ["SBER", "GAZP", "LKOH", "ROSN", "NVTK"]

# Default timeframes: M1 (base) + D1 (for ATR/levels).
# M5/M15/H1 are resampled from M1 on the fly.
DEFAULT_TIMEFRAMES: list[int] = [1, 24]
