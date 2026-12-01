"""Aggregated (resampled) candles: M5, M15, H1 from M1.

Separate table from `candles` because:
- M1 is the base (source), lives in `candles` (timeframe=1).
- D1 is base context, lives in `candles` (timeframe=24).
- M5/M15/H1 are DERIVED — materialised here to speed up grids
  (no on-the-fly resampling in every backtest).

Schema mirrors `candles` minus `asset_type` and `value` (those are
M1-specific; aggregate bars only need OHLCV).
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CandleAgg(Base):
    """One aggregated candle (M5 / M15 / H1)."""

    __tablename__ = "candles_agg"
    __table_args__ = (
        UniqueConstraint(
            "symbol",
            "timeframe",
            "timestamp",
            name="uq_candles_agg_symbol_tf_ts",
        ),
        Index(
            "ix_candles_agg_symbol_tf_ts",
            "symbol",
            "timeframe",
            "timestamp",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    timeframe: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    open: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )
