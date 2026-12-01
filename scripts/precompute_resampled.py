"""Pre-resample M1 -> M5, M15, H1 into candles_agg.

For each ticker, reads M1 from `candles`, resamples via pandas,
inserts into `candles_agg` with INSERT OR IGNORE (idempotent).

Usage:
    python -m scripts.precompute_resampled --tickers SBER --timeframes M5
    python -m scripts.precompute_resampled --tickers SBER,GAZP --timeframes M5,M15,H1
    python -m scripts.precompute_resampled  # all loaded M1 tickers, all TFs
"""

import argparse
import logging
import time
from datetime import date

import pandas as pd
from sqlalchemy import func, select, text

from app.db.session import SessionLocal
from app.models.candle import Candle
from app.models.candle_agg import CandleAgg

logger = logging.getLogger("precompute_resampled")

TF_MAP = {"M5": 5, "M15": 15, "H1": 60}
DEFAULT_TFS = ["M5", "M15", "H1"]


def parse_list(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="precompute_resampled",
        description="Resample M1 -> M5/M15/H1 in candles_agg",
    )
    p.add_argument(
        "--tickers",
        type=parse_list,
        default=None,
        help="Comma list. Default: all tickers with M1 in DB.",
    )
    p.add_argument(
        "--timeframes",
        type=parse_list,
        default=DEFAULT_TFS,
        help="M5,M15,H1 (default all three).",
    )
    p.add_argument(
        "--start",
        type=date.fromisoformat,
        default=None,
    )
    p.add_argument(
        "--end",
        type=date.fromisoformat,
        default=None,
    )
    p.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip (ticker, TF) if candles_agg already has data.",
    )
    p.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    return p


def _tickers_with_m1() -> list[str]:
    with SessionLocal() as db:
        stmt = (
            select(Candle.symbol)
            .where(Candle.timeframe == 1)
            .distinct()
            .order_by(Candle.symbol)
        )
        return [r for r in db.execute(stmt).scalars().all()]


def _has_agg_data(
    symbol: str,
    timeframe: int,
    start: date | None,
    end: date | None,
) -> bool:
    with SessionLocal() as db:
        stmt = select(func.count(CandleAgg.id)).where(
            CandleAgg.symbol == symbol,
            CandleAgg.timeframe == timeframe,
        )
        if start is not None:
            stmt = stmt.where(
                CandleAgg.timestamp >= pd.Timestamp(start).to_pydatetime(),
            )
        if end is not None:
            stmt = stmt.where(
                CandleAgg.timestamp <= pd.Timestamp(end).to_pydatetime(),
            )
        return (db.execute(stmt).scalar() or 0) > 0


def _load_m1(symbol: str, start: date | None, end: date | None) -> pd.DataFrame:
    with SessionLocal() as db:
        stmt = select(
            Candle.timestamp,
            Candle.open,
            Candle.high,
            Candle.low,
            Candle.close,
            Candle.volume,
        ).where(
            Candle.symbol == symbol,
            Candle.timeframe == 1,
        )
        if start is not None:
            stmt = stmt.where(
                Candle.timestamp >= pd.Timestamp(start).to_pydatetime(),
            )
        if end is not None:
            stmt = stmt.where(
                Candle.timestamp <= pd.Timestamp(end).to_pydatetime(),
            )
        stmt = stmt.order_by(Candle.timestamp)
        rows = db.execute(stmt).all()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(
        rows,
        columns=["timestamp", "open", "high", "low", "close", "volume"],
    )
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.set_index("timestamp")
    for c in ("open", "high", "low", "close"):
        df[c] = df[c].astype(float)
    df["volume"] = df["volume"].astype("int64")
    return df


def _resample(df: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Resample M1 to N-minute OHLCV."""
    rule = f"{minutes}min"
    agg = df.resample(rule, label="left", closed="left").agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    )
    agg = agg.dropna(subset=["open", "high", "low", "close"])
    return agg


def _save_agg(
    symbol: str,
    timeframe: int,
    df: pd.DataFrame,
) -> int:
    """Bulk insert with INSERT OR IGNORE. Returns inserted count."""
    if df.empty:
        return 0

    rows = [
        (
            symbol,
            timeframe,
            ts.to_pydatetime(),
            float(row["open"]),
            float(row["high"]),
            float(row["low"]),
            float(row["close"]),
            int(row["volume"]) if not pd.isna(row["volume"]) else 0,
        )
        for ts, row in df.iterrows()
    ]

    # Batch of 1000.
    BATCH = 1000
    inserted = 0
    with SessionLocal() as db:
        for i in range(0, len(rows), BATCH):
            batch = rows[i : i + BATCH]
            stmt = text(
                "INSERT OR IGNORE INTO candles_agg "
                "(symbol, timeframe, timestamp, open, high, low, close, volume) "
                "VALUES (:symbol, :tf, :ts, :o, :h, :l, :c, :v)"
            )
            for r in batch:
                result = db.execute(
                    stmt,
                    {
                        "symbol": r[0],
                        "tf": r[1],
                        "ts": r[2],
                        "o": r[3],
                        "h": r[4],
                        "l": r[5],
                        "c": r[6],
                        "v": r[7],
                    },
                )
                inserted += result.rowcount
            db.commit()
    return inserted


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    tickers = args.tickers or _tickers_with_m1()
    if not tickers:
        raise SystemExit("No tickers with M1 in DB")

    tfs = [TF_MAP[t.upper()] for t in args.timeframes]
    print(f"\n=== Precompute resampled ===")
    print(f"Tickers: {len(tickers)} ({', '.join(tickers)})")
    print(f"TFs:     {tfs}")
    print(f"Skip:    {args.skip_existing}\n")

    total_pairs = 0
    total_inserted = 0
    t0 = time.time()

    for ticker in tickers:
        print(f"\n{ticker}:")
        for tf in tfs:
            if args.skip_existing and _has_agg_data(
                ticker,
                tf,
                args.start,
                args.end,
            ):
                print(f"  TF={tf:3} SKIP (already exists)")
                continue

            df_m1 = _load_m1(ticker, args.start, args.end)
            if df_m1.empty:
                print(f"  TF={tf:3} SKIP (no M1)")
                continue

            df_agg = _resample(df_m1, tf)
            inserted = _save_agg(ticker, tf, df_agg)
            print(
                f"  TF={tf:3} M1={len(df_m1):>7} -> "
                f"agg={len(df_agg):>6}  inserted={inserted:>6}"
            )
            total_pairs += 1
            total_inserted += inserted

    elapsed = time.time() - t0
    print(f"\n=== Summary ===")
    print(f"Pairs processed: {total_pairs}")
    print(f"Total inserted:  {total_inserted:,}")
    print(f"Time: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
