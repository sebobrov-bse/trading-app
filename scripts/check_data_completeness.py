"""Check data completeness for all tickers x timeframes.

Reports: candle count, first/last timestamp, expected gaps.

Usage:
    python -m scripts.check_data_completeness
    python -m scripts.check_data_completeness --tickers SBER,GAZP
"""

import argparse
import csv
import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models.candle import Candle
from app.tickers import DEFAULT_TIMEFRAMES, MOEX_UNIVERSE

logger = logging.getLogger("completeness")


def parse_tickers(value: str) -> list[str]:
    return [x.strip().upper() for x in value.split(",") if x.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="check_data_completeness",
        description="Check data completeness for all tickers x TF",
    )
    p.add_argument("--tickers", type=parse_tickers, default=None)
    p.add_argument("--timeframes", default="1,24")
    p.add_argument("--start", type=date.fromisoformat, default=date(2024, 1, 1))
    p.add_argument("--end", type=date.fromisoformat, default=date(2024, 12, 31))
    p.add_argument("--csv-out", default="data/completeness_report.csv")
    p.add_argument("--log-level", default="WARNING", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return p


# Expected trading days in 2024 (MOEX): ~247 trading days.
EXPECTED_D1 = 247

# M1 bars per trading day (MOEX stocks: 09:50-18:50 + evening 19:00-23:50,
# ~13 hours = ~780 min, minus some gaps -> ~750).
EXPECTED_M1_PER_DAY = 750
EXPECTED_M1 = EXPECTED_D1 * EXPECTED_M1_PER_DAY  # ~185_250


def expected_count(timeframe: int) -> int:
    if timeframe == 24:
        return EXPECTED_D1
    if timeframe == 1:
        return EXPECTED_M1
    return 0


def check_one(
    session,
    symbol: str,
    timeframe: int,
    start: date,
    end: date,
) -> dict:
    """Return {count, first, last, gaps_pct}."""
    stmt = select(
        func.count(Candle.id),
        func.min(Candle.timestamp),
        func.max(Candle.timestamp),
    ).where(
        Candle.symbol == symbol,
        Candle.timeframe == timeframe,
        Candle.timestamp >= datetime.combine(start, datetime.min.time()),
        Candle.timestamp <= datetime.combine(end, datetime.max.time()),
    )
    count, first, last = session.execute(stmt).one()

    expected = expected_count(timeframe)
    gaps_pct = 0.0
    if expected > 0 and count > 0:
        gaps_pct = max(0.0, 100.0 * (1.0 - count / expected))
    elif count == 0:
        gaps_pct = 100.0

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "count": count or 0,
        "first": first.date().isoformat() if first else "—",
        "last": last.date().isoformat() if last else "—",
        "gaps_pct": round(gaps_pct, 1),
    }


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(level=args.log_level)

    tickers = args.tickers or MOEX_UNIVERSE
    timeframes = [int(x) for x in args.timeframes.split(",") if x.strip()]

    rows: list[dict] = []
    with SessionLocal() as db:
        for symbol in tickers:
            for tf in timeframes:
                rows.append(check_one(db, symbol, tf, args.start, args.end))

    # Console table.
    print(f"\n{'Ticker':<8} {'TF':>3} {'Candles':>10} {'First':>12} {'Last':>12} {'Gaps%':>7}")
    print("-" * 60)
    for r in rows:
        warn = ""
        if r["gaps_pct"] > 5:
            warn = "  ⚠"
        print(
            f"{r['symbol']:<8} {r['timeframe']:>3} {r['count']:>10,} "
            f"{r['first']:>12} {r['last']:>12} {r['gaps_pct']:>6.1f}%{warn}"
        )
    print("-" * 60)

    # Summary.
    total = len(rows)
    full = sum(1 for r in rows if r["gaps_pct"] <= 5)
    partial = sum(1 for r in rows if 5 < r["gaps_pct"] <= 50)
    missing = sum(1 for r in rows if r["gaps_pct"] > 50)
    print(f"\nSummary: {full} full, {partial} partial, {missing} missing (out of {total})")

    # CSV.
    csv_path = Path(args.csv_out)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["symbol", "timeframe", "count", "first", "last", "gaps_pct"],
        )
        w.writeheader()
        w.writerows(rows)
    print(f"\nCSV saved: {csv_path}")


if __name__ == "__main__":
    main()
