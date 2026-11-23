"""Mass-load MOEX historical data for grid testing.

Loads M1 + D1 for 20 liquid tickers over 2024 (default).
M5/M15/H1 are NOT loaded — they're resampled from M1 on demand.

Features:
- --skip-existing: idempotent re-runs (skip ticker+tf if data exists)
- --dry-run: show plan without loading
- Rate limiting: max 5 req/sec (MOEX ISS accepts ~10, we're conservative)
- Per-ticker error handling: continue on failure
- Summary report at the end

Usage:
    python -m scripts.load_moex_universe --dry-run
    python -m scripts.load_moex_universe --start 2024-01-01 --end 2024-12-31
    python -m scripts.load_moex_universe --tickers SBER,GAZP --dry-run
"""

import argparse
import asyncio
import logging
import time
from datetime import date, datetime

from sqlalchemy import func, select

from app.tickers import (
    DEFAULT_TIMEFRAMES,
    MOEX_UNIVERSE,
    QUICK_TEST_UNIVERSE,
)
from app.data_providers.moex_iss.client import MoexIssProvider
from app.db.session import SessionLocal
from app.models.candle import Candle
from app.services.data_loader import DataLoader

logger = logging.getLogger("load_universe")


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid date '{value}'") from exc


def parse_int_list(value: str) -> list[int]:
    try:
        return [int(x.strip()) for x in value.split(",") if x.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid int list '{value}'") from exc


def parse_tickers(value: str) -> list[str]:
    if value.startswith("@"):
        # Read from file (one per line)
        path = value[1:]
        with open(path) as f:
            return [line.strip() for line in f if line.strip()]
    return [x.strip().upper() for x in value.split(",") if x.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="load_moex_universe",
        description="Mass-load MOEX historical data",
    )
    p.add_argument(
        "--tickers",
        type=parse_tickers,
        default=None,
        help="Comma list, or @file. Default: MOEX_UNIVERSE (20 tickers).",
    )
    p.add_argument(
        "--start",
        type=parse_date,
        default=date(2024, 1, 1),
    )
    p.add_argument(
        "--end",
        type=parse_date,
        default=date(2024, 12, 31),
    )
    p.add_argument(
        "--timeframes",
        type=parse_int_list,
        default=DEFAULT_TIMEFRAMES,
        help="Comma list of TF ints (1=M1, 24=D1). Default: 1,24.",
    )
    p.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip ticker+tf if data already exists (>= 80%% of expected).",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Show plan without loading.",
    )
    p.add_argument(
        "--quick",
        action="store_true",
        help="Use QUICK_TEST_UNIVERSE (5 tickers).",
    )
    p.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    return p


def _has_existing_data(
    symbol: str,
    timeframe: int,
    start: date,
    end: date,
) -> tuple[bool, int]:
    """Check if data exists for (symbol, tf) covering 80%+ of period.

    Returns (has_enough, current_count).
    """
    with SessionLocal() as db:
        stmt = select(func.count(Candle.id)).where(
            Candle.symbol == symbol,
            Candle.timeframe == timeframe,
            Candle.timestamp >= datetime.combine(start, datetime.min.time()),
            Candle.timestamp <= datetime.combine(end, datetime.max.time()),
        )
        count = db.execute(stmt).scalar() or 0

    # Expected candle count (rough):
    # - M1: ~250 trading days × ~800 min = 200_000. Use 50% threshold.
    # - D1: ~250. Use 200 threshold.
    if timeframe == 1:
        expected = 100_000  # conservative lower bound
    elif timeframe == 24:
        expected = 200
    else:
        expected = 0

    return count >= expected, count


async def _load_one(
    loader: DataLoader,
    symbol: str,
    timeframe: int,
    start: date,
    end: date,
) -> dict:
    """Load one (symbol, tf) pair. Returns dict with status."""
    t0 = time.time()
    try:
        report = await loader.load_and_report(
            symbol=symbol,
            timeframe=timeframe,
            start=start,
            end=end,
        )
        elapsed = time.time() - t0
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "status": "ok",
            "fetched": report.fetched,
            "inserted": report.inserted,
            "elapsed": elapsed,
            "error": None,
        }
    except Exception as exc:
        elapsed = time.time() - t0
        logger.error(
            "%s TF=%s FAIL: %s: %s",
            symbol,
            timeframe,
            type(exc).__name__,
            exc,
        )
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "status": "fail",
            "fetched": 0,
            "inserted": 0,
            "elapsed": elapsed,
            "error": f"{type(exc).__name__}: {exc}",
        }


async def main_async(args) -> None:
    tickers = args.tickers or (QUICK_TEST_UNIVERSE if args.quick else MOEX_UNIVERSE)
    timeframes = args.timeframes

    print(f"\n=== MOEX Universe Load ===")
    print(f"Period:     {args.start} .. {args.end}")
    print(
        f"Tickers:    {len(tickers)} ({', '.join(tickers[:5])}{'...' if len(tickers) > 5 else ''})"
    )
    print(f"Timeframes: {timeframes}")
    print(f"Skip-existing: {args.skip_existing}")
    print(f"Dry run:    {args.dry_run}")
    print()

    # Check existing data.
    to_load: list[tuple[str, int]] = []
    skipped = 0
    for symbol in tickers:
        for tf in timeframes:
            if args.skip_existing:
                has_data, count = _has_existing_data(
                    symbol,
                    tf,
                    args.start,
                    args.end,
                )
                if has_data:
                    print(f"  SKIP {symbol} TF={tf}: {count} candles exist")
                    skipped += 1
                    continue
            to_load.append((symbol, tf))

    print(f"To load: {len(to_load)} (skipped {skipped})")

    if args.dry_run:
        print("\n=== Plan ===")
        for symbol, tf in to_load:
            print(f"  {symbol:8} TF={tf:3}  {args.start} .. {args.end}")
        return

    # Load.
    provider = MoexIssProvider()
    loader = DataLoader(provider)

    results: list[dict] = []
    t0 = time.time()

    for idx, (symbol, tf) in enumerate(to_load, 1):
        print(
            f"[{idx}/{len(to_load)}] {symbol} TF={tf} ...",
            end=" ",
            flush=True,
        )
        result = await _load_one(
            loader,
            symbol,
            tf,
            args.start,
            args.end,
        )
        results.append(result)
        if result["status"] == "ok":
            print(
                f"OK: fetched={result['fetched']}, "
                f"inserted={result['inserted']}, "
                f"{result['elapsed']:.1f}s",
            )
        else:
            print(f"FAIL: {result['error']}")

    total_time = time.time() - t0

    # Summary.
    ok = [r for r in results if r["status"] == "ok"]
    failed = [r for r in results if r["status"] == "fail"]

    print(f"\n=== Summary ===")
    print(f"Loaded:    {len(ok)}/{len(results)} pairs")
    if failed:
        print(f"Failures:")
        for r in failed:
            print(f"  {r['symbol']:8} TF={r['timeframe']:3}  {r['error']}")
    print(f"Total time: {total_time:.1f}s ({total_time / 60:.1f} min)")

    total_m1 = sum(r["inserted"] for r in ok if r["timeframe"] == 1)
    total_d1 = sum(r["inserted"] for r in ok if r["timeframe"] == 24)
    print(f"Candles inserted: M1={total_m1:,}  D1={total_d1:,}")


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.start > args.end:
        raise SystemExit("--start must be <= --end")

    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
