"""Baseline grid for 3 Gerchik patterns.

Runs GerchikRejection, GerchikBreakout, GerchikFalseBreakout across
tickers x timeframes, all with DEFAULT params (no optimization).

Multiprocessing: one process per ticker. Each process has own
SQLite connection (spawn mode on Windows re-imports modules).
WAL mode allows concurrent readers; writers serialize via timeout.

Usage:
    python -m scripts.grid_gerchik_baseline --tickers SBER --timeframes 5 --patterns rejection
    python -m scripts.grid_gerchik_baseline --tickers SBER,GAZP,LKOH --timeframes 5,15,60
"""

import argparse
import logging
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from app.grid_thresholds import is_meaningful
from app.schemas.backtest import BacktestRequest
from app.services.backtest_service import run_backtest

logger = logging.getLogger("grid_baseline")

# Map short pattern names -> full strategy names.
PATTERN_MAP = {
    "rejection": "gerchik_rejection",
    "breakout": "gerchik_breakout",
    "false_breakout": "gerchik_false_breakout",
}

# Default tickers for baseline (7 liquid MOEX names).
DEFAULT_TICKERS = ["SBER", "GAZP", "LKOH", "ROSN", "MOEX", "VTBR", "MTSS"]

# Default TFs in minutes.
DEFAULT_TFS = [5, 15, 60]


def parse_list(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


def parse_int_list(value: str) -> list[int]:
    try:
        return [int(x.strip()) for x in value.split(",") if x.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid int list '{value}'") from exc


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid date '{value}'") from exc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="grid_gerchik_baseline",
        description="Baseline grid for 3 Gerchik patterns",
    )
    p.add_argument("--tickers", type=parse_list, default=DEFAULT_TICKERS)
    p.add_argument("--timeframes", type=parse_int_list, default=DEFAULT_TFS)
    p.add_argument(
        "--patterns",
        type=parse_list,
        default=["rejection", "breakout", "false_breakout"],
    )
    p.add_argument("--start", type=parse_date, default=date(2024, 1, 1))
    p.add_argument("--end", type=parse_date, default=date(2024, 12, 30))
    p.add_argument(
        "--workers",
        type=int,
        default=min(3, os.cpu_count() or 4),
    )
    p.add_argument(
        "--output",
        default="data/grid_gerchik_baseline.csv",
    )
    p.add_argument(
        "--profile",
        choices=["baseline", "relaxed"],
        default="baseline",
        help="baseline: default GerchikConfig; relaxed: loosened filters",
    )
    p.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    return p


def _run_one(
    ticker: str,
    pattern_short: str,
    timeframe: int,
    start: date,
    end: date,
    profile: str = "baseline",
) -> dict:
    """Run one backtest. Returns enriched row dict."""
    from app.strategies.gerchik.config import GerchikConfig
    from app.strategies.gerchik.relaxed_config import RELAXED_OVERRIDES

    strategy = PATTERN_MAP[pattern_short]
    t0 = time.time()
    try:
        # Build params: relaxed profile overrides via system_config.
        if profile == "relaxed":
            params = {"system_config": GerchikConfig(**RELAXED_OVERRIDES)}
        else:
            params = {}  # defaults from strategy

        request = BacktestRequest(
            symbol=ticker,
            timeframe=timeframe,
            start=start,
            end=end,
            strategy=strategy,
            params=params,
            cash=100_000.0,
            commission=0.0004,
        )
        result = run_backtest(request)
        elapsed = time.time() - t0

        row = {
            "status": "ok",
            "backtest_id": result.id,
            "ticker": ticker,
            "pattern": pattern_short,
            "timeframe": timeframe,
            "trades": result.trades,
            "win_rate": result.win_rate,
            "profit_factor": result.profit_factor,
            "pnl": result.pnl,
            "pnl_pct": result.pnl_percent,
            "sharpe": result.sharpe,
            "sortino": result.sortino,
            "calmar": result.calmar,
            "max_dd": result.max_drawdown,
            "avg_win": result.avg_win,
            "avg_loss": result.avg_loss,
            "elapsed_s": round(elapsed, 1),
        }

        # Diagnostics: разворачиваем counters в колонки c_<name>.
        counters = getattr(result, "counters", None) or {}
        for k, v in counters.items():
            row[f"c_{k}"] = v

        return row
    except Exception as exc:
        logger.error(
            "FAIL %s %s TF=%s: %s: %s",
            ticker,
            pattern_short,
            timeframe,
            type(exc).__name__,
            exc,
        )
        return {
            "status": "fail",
            "ticker": ticker,
            "pattern": pattern_short,
            "timeframe": timeframe,
            "error": f"{type(exc).__name__}: {exc}",
        }


def _enrich(row: dict) -> dict:
    """Add expectancy, avg_rr, recovery_factor, is_meaningful."""
    if row.get("status") != "ok":
        row.update(
            {
                "expectancy": None,
                "avg_rr": None,
                "recovery_factor": None,
                "is_meaningful": False,
            }
        )
        return row

    trades = row.get("trades", 0) or 0
    wr = row.get("win_rate", 0) or 0  # already a fraction (0..1)
    avg_win = row.get("avg_win", 0) or 0
    avg_loss = abs(row.get("avg_loss", 0) or 0)

    if trades > 0 and (avg_win > 0 or avg_loss > 0):
        expectancy = wr * avg_win - (1 - wr) * avg_loss
        avg_rr = avg_win / avg_loss if avg_loss > 0 else None
    else:
        expectancy = 0.0
        avg_rr = None

    pnl_pct = row.get("pnl_pct", 0) or 0
    max_dd = row.get("max_dd", 0) or 0
    recovery_factor = (pnl_pct / max_dd) if max_dd > 0 else None

    row["expectancy"] = round(expectancy, 2)
    row["avg_rr"] = round(avg_rr, 3) if avg_rr is not None else None
    row["recovery_factor"] = round(recovery_factor, 3) if recovery_factor is not None else None
    row["is_meaningful"] = is_meaningful(row)
    return row


def _run_ticker_worker(args_tuple):
    """Worker: run all (pattern, TF) combos for one ticker."""
    ticker, patterns, timeframes, start, end, profile = args_tuple
    results = []
    for pattern in patterns:
        for tf in timeframes:
            row = _run_one(ticker, pattern, tf, start, end, profile)
            results.append(_enrich(row))
    return results


def _print_summary(df: pd.DataFrame) -> None:
    """Console summary: full table + top-N + per-pattern."""
    ok = df[df["status"] == "ok"]

    if ok.empty:
        print("\nNo successful backtests.")
        return

    # Full table.
    print(
        f"\n{'Pattern':<14} {'Ticker':<6} {'TF':>4} "
        f"{'Trades':>7} {'PF':>6} {'Sharpe':>7} "
        f"{'MaxDD':>7} {'Meaningful':>11}"
    )
    print("-" * 75)
    for _, r in ok.iterrows():
        mark = "OK" if r["is_meaningful"] else "  "
        pf = f"{r['profit_factor']:.2f}" if pd.notna(r["profit_factor"]) else "—"
        print(
            f"{r['pattern']:<14} {r['ticker']:<6} {int(r['timeframe']):>4} "
            f"{int(r['trades']):>7} {pf:>6} "
            f"{r['sharpe']:>7.3f} {r['max_dd']:>6.2f}% "
            f"{mark:>11}"
        )

    # Meaningful count.
    n_meaningful = int(ok["is_meaningful"].sum())
    print(f"\nMeaningful: {n_meaningful} / {len(ok)}")

    # Top-10 by PF.
    print("\n=== Top-10 by Profit Factor ===")
    top_pf = ok.nlargest(10, "profit_factor")
    for _, r in top_pf.iterrows():
        print(
            f"  {r['pattern']:<14} {r['ticker']:<6} "
            f"TF={int(r['timeframe']):>2}  PF={r['profit_factor']:.2f}  "
            f"Sharpe={r['sharpe']:.2f}  Trades={int(r['trades'])}"
        )

    # Top-10 by Sharpe.
    print("\n=== Top-10 by Sharpe ===")
    top_sh = ok.nlargest(10, "sharpe")
    for _, r in top_sh.iterrows():
        print(
            f"  {r['pattern']:<14} {r['ticker']:<6} "
            f"TF={int(r['timeframe']):>2}  Sharpe={r['sharpe']:.2f}  "
            f"PF={r['profit_factor']:.2f}  Trades={int(r['trades'])}"
        )

    # Per-pattern.
    print("\n=== Per-pattern summary ===")
    for pattern in ok["pattern"].unique():
        sub = ok[ok["pattern"] == pattern]
        n = len(sub)
        n_meaningful = int(sub["is_meaningful"].sum())
        avg_sharpe = sub["sharpe"].mean()
        avg_pf = sub["profit_factor"].mean()
        best = sub.loc[sub["sharpe"].idxmax()]
        print(
            f"  {pattern:<14} n={n:<2} meaningful={n_meaningful:<2} "
            f"avg_sharpe={avg_sharpe:+.2f} avg_pf={avg_pf:.2f} "
            f"best={best['ticker']} TF={int(best['timeframe'])} "
            f"(Sharpe={best['sharpe']:.2f})"
        )


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.start > args.end:
        raise SystemExit("--start must be <= --end")

    patterns = [p for p in args.patterns if p in PATTERN_MAP]
    if not patterns:
        raise SystemExit(f"No valid patterns. Choose from: {list(PATTERN_MAP)}")

    # Smoke test: check that candles_agg has data for these TFs.
    # (We don't strictly need this, but early error is better.)

    print(f"\n=== Gerchik Baseline Grid ===")
    print(f"Tickers:    {len(args.tickers)} ({', '.join(args.tickers)})")
    print(f"Timeframes: {args.timeframes}")
    print(f"Patterns:   {patterns}")
    print(f"Period:     {args.start} .. {args.end}")
    print(f"Profile:    {args.profile}")
    print(f"Workers:    {args.workers}")
    print(f"Output:     {args.output}")
    print()

    # Prepare tasks.
    tasks = [
        (t, patterns, args.timeframes, args.start, args.end, args.profile) for t in args.tickers
    ]

    # Run in parallel.
    t_start = time.time()
    all_results: list[dict] = []

    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(_run_ticker_worker, t) for t in tasks]
        for i, future in enumerate(as_completed(futures), 1):
            try:
                rows = future.result()
                all_results.extend(rows)
                done = sum(1 for r in all_results if r["status"] == "ok")
                fail = sum(1 for r in all_results if r["status"] == "fail")
                print(
                    f"[{i}/{len(tasks)}] done: ok={done} fail={fail} "
                    f"({time.time() - t_start:.0f}s)",
                )
            except Exception as exc:
                logger.error("Worker crash: %s", exc)

    elapsed = time.time() - t_start
    print(f"\nTotal: {len(all_results)} results in {elapsed:.1f}s")

    # Build DataFrame.
    df = pd.DataFrame(all_results)

    # Reorder columns.
    base_cols = [
        "pattern",
        "ticker",
        "timeframe",
        "backtest_id",
        "status",
        "trades",
        "win_rate",
        "profit_factor",
        "pnl",
        "pnl_pct",
        "sharpe",
        "sortino",
        "calmar",
        "max_dd",
        "expectancy",
        "avg_win",
        "avg_loss",
        "avg_rr",
        "recovery_factor",
        "is_meaningful",
        "elapsed_s",
        "error",
    ]
    counter_cols = sorted([c for c in df.columns if c.startswith("c_")])
    ordered = [c for c in base_cols if c in df.columns] + counter_cols
    df = df[ordered]

    # Add run timestamp.
    df["run_timestamp"] = datetime.now().isoformat(timespec="seconds")

    # Save CSVs.
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"\nCSV saved: {out_path}")

    # Per-pattern CSVs.
    for pattern in df["pattern"].dropna().unique():
        sub = df[df["pattern"] == pattern]
        sub_path = out_path.parent / f"grid_gerchik_{pattern}.csv"
        sub.to_csv(sub_path, index=False)
        print(f"  per-pattern: {sub_path}")

    # Print summary.
    _print_summary(df)


if __name__ == "__main__":
    main()
