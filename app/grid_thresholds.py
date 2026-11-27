"""Thresholds for 'meaningful' grid results.

If a backtest fails ANY of these — is_meaningful=False.
Thresholds are NOT hardcoded in grid script, so they can be relaxed
after seeing baseline results (that's why it's a config, not constants).
"""

# Minimum closed trades to consider result statistically significant.
MIN_TRADES = 20

# Profit factor (gross_win / gross_loss). Must be > 1.0 to be profitable.
MIN_PROFIT_FACTOR = 1.0

# Max drawdown, %. Above 20% — too risky.
MAX_DRAWDOWN_PCT = 20.0

# Sharpe ratio (annualized, risk-free=0).
MIN_SHARPE = 0.5

# Expectancy (avg profit per trade in RUB). Must be positive.
MIN_EXPECTANCY = 0.0

# Realized win/loss ratio (avg_win / avg_loss).
MIN_AVG_RR = 1.5

# Recovery factor (return% / drawdown%). 2.0 = return is 2× DD.
MIN_RECOVERY_FACTOR = 2.0


def is_meaningful(row: dict) -> bool:
    """Check if a grid row passes all 'meaningful' filters."""
    if (row.get("trades") or 0) < MIN_TRADES:
        return False
    if (row.get("profit_factor") or 0) < MIN_PROFIT_FACTOR:
        return False
    if (row.get("max_dd") or 100) > MAX_DRAWDOWN_PCT:
        return False
    if (row.get("sharpe") or 0) < MIN_SHARPE:
        return False
    if (row.get("expectancy") or 0) < MIN_EXPECTANCY:
        return False
    if (row.get("avg_rr") or 0) < MIN_AVG_RR:
        return False

    rf = row.get("recovery_factor")
    if rf is None or rf < MIN_RECOVERY_FACTOR:
        return False

    return True
