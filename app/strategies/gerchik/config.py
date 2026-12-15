"""Gerchik system configuration.

All numeric parameters for the Gerchik precomputation live here.
Modules receive a GerchikConfig instance and read from it — no
hardcoded magic numbers anywhere else in the codebase.

Defaults follow Larry Levin / Gerchik methodology as described in
S.2a spec. Override at runtime for grid optimization (S.2e).
"""

from pydantic import BaseModel, Field


class GerchikConfig(BaseModel):
    """All parameters for the Gerchik precomputation pipeline."""

    # ---- ATR ----
    atr_period: int = Field(default=5, ge=2, le=30)
    atr_small_k: float = Field(default=0.333, gt=0, lt=1)
    atr_big_k: float = Field(default=2.0, gt=1, lt=10)
    atr_fallback_min_bars: int = Field(default=3, ge=1, le=30)

    # ---- Impulse bar / strong move ----
    n_strong: int = Field(default=3, ge=2, le=10)
    k_impulse: float = Field(default=1.5, gt=1, lt=10)
    k_strong_path: float = Field(default=2.0, gt=1, lt=10)

    # ---- Stop detection ----
    m_cons: int = Field(default=2, ge=1, le=5)
    long_tail_threshold: float = Field(default=0.5, gt=0, lt=1)

    # ---- Correction ----
    fib_min: float = Field(default=0.236, gt=0, lt=1)
    fib_max: float = Field(default=0.618, gt=0, lt=1)
    k_resume: int = Field(default=2, ge=1, le=5)

    # ---- Levels: identification ----
    level_merge_pct: float = Field(default=0.001, gt=0, lt=0.05)
    min_level_score: int = Field(default=5, ge=1, le=20)

    # ---- Levels: base scores ----
    score_trend_break: int = Field(default=4, ge=1, le=10)
    score_mirror: int = Field(default=3, ge=1, le=10)
    score_limit_player: int = Field(default=3, ge=1, le=10)
    score_historical: int = Field(default=3, ge=1, le=10)
    score_paranormal_bar: int = Field(default=2, ge=1, le=10)
    score_consolidation: int = Field(default=2, ge=1, le=10)
    score_air: int = Field(default=1, ge=1, le=10)

    # ---- Levels: bonuses ----
    bonus_false_breakout: int = Field(default=1, ge=0, le=5)
    bonus_round_number: int = Field(default=1, ge=0, le=5)
    bonus_extra_touches: int = Field(default=1, ge=0, le=5)
    bonus_extra_touches_max: int = Field(default=2, ge=0, le=5)
    bonus_higher_tf_match: int = Field(default=1, ge=0, le=5)
    bonus_first_hour: int = Field(default=1, ge=0, le=5)

    # ---- Levels: penalties ----
    penalty_chop: int = Field(default=-2, ge=-5, le=0)
    penalty_body_only: int = Field(default=-1, ge=-5, le=0)
    penalty_infected_zone: int = Field(default=-1, ge=-5, le=0)

    # ---- Levels: detection thresholds ----
    touches_for_limit_player: int = Field(default=3, ge=2, le=10)
    round_number_step: float = Field(default=25.0, gt=0)
    round_number_tolerance_pct: float = Field(default=0.002, gt=0, lt=0.05)
    chop_lookback: int = Field(default=20, ge=5, le=100)

    # ---- Energy ----
    energy_window_min: int = Field(default=3, ge=2, le=10)
    energy_window_max: int = Field(default=10, ge=3, le=30)
    energy_small_k: float = Field(default=0.6, gt=0, lt=1)
    energy_big_k: float = Field(default=2.0, gt=1, lt=10)
    energy_accumulation_pct: float = Field(default=0.6, gt=0, lt=1)
    energy_distribution_pct: float = Field(default=0.4, gt=0, lt=1)
    energy_exhaustion_atr: float = Field(default=0.1, gt=0, lt=1)

    # ---- path_ratio ----
    atr_filter_threshold: float = Field(default=0.75, gt=0, lt=5)
    allow_ath_override: bool = True

    # ---- Lookback ----
    key_points_lookback_days: int = Field(default=365, ge=30, le=2000)

    # ---- Rejection pattern (S.2b: БСУ/БПУ1/БПУ2) ----
    # Допуск касания БПУ1: max(ticks*tick_size, pct*level). Защищает
    # от scale-зависимости: на SBER 1 тик=0.01₽, на GAZP — тоже.
    tolerance_bpu1_ticks: int = Field(default=2, ge=0, le=20)
    # Мягкий фильтр БСУ (v1): если True — rejection пропускает уровни
    # без bcu_bar_index. Дефолт False (старое поведение), включаем
    # в relaxed_config.py и после регрессии — в базовом конфиге.
    require_bcu: bool = Field(default=False)
    tolerance_bpu1_pct: float = Field(default=0.0002, gt=0, lt=0.01)
    tick_size: float = Field(default=0.01, gt=0)

    # «Та же плоскость» БПУ2: high(BPU2) <= high(BPU1) * (1 + tol).
    bpu2_plane_tolerance: float = Field(default=0.001, gt=0, lt=0.05)

    # ---- Stop / luff / R:R ----
    stop_loss_pct: float = Field(default=0.002, gt=0, lt=0.05)
    luff_ratio: float = Field(default=0.20, gt=0, lt=1.0)
    min_rr: float = Field(default=3.0, ge=1.0, le=10.0)
    room_to_move_multiplier: float = Field(default=4.0, ge=1.0, le=10.0)

    # ---- M1 timing (rejection) ----
    m1_timing_mode: str = Field(default="strict")

    # ---- Session / time filters ----
    session_end_main: str = Field(default="18:45")
    session_end_evening: str = Field(default="23:50")
    use_evening_session: bool = Field(default=False)
    position_timeout_hours: float = Field(default=0.0, ge=0.0, le=72.0)
    entry_time_filter_start: str = Field(default="12:00")
    entry_time_filter_end: str = Field(default="13:30")
    use_entry_time_filter: bool = Field(default=False)

    # ---- Commission (rejection) ----
    commission_rate: float = Field(default=0.0002, gt=0, lt=0.01)
    include_commission_in_tp: bool = Field(default=True)

    # ---- Breakout pattern (S.2c: Пробой) ----
    # Distance от уровня для Stop-ордера: max(ticks*tick_size, pct*level).
    breakout_stop_order_offset_ticks: int = Field(default=2, ge=0, le=20)
    breakout_stop_order_offset_pct: float = Field(default=0.0002, gt=0, lt=0.01)

    # Отмена Setup: если цена ушла от уровня больше, чем на N × stop_size.
    breakout_cancel_distance: float = Field(default=2.0, gt=0, lt=10)

    # Время жизни Setup: 12 M5 = 1 час. Если не сработал — expired.
    breakout_max_wait_bars: int = Field(default=12, ge=1, le=100)

    # Хвост пробойного M1-бара: если > tail_threshold × range, это "большой"
    # хвост, и технический стоп за ним может быть слишком широким.
    breakout_tail_threshold: float = Field(default=0.5, gt=0, lt=1)

    # Сильное движение ДО подхода к уровню: > strong_move_atr × ATR.
    # Если да — требуем 2 бара закрепления вместо 1.
    breakout_strong_move_atr: float = Field(default=3.0, gt=0, lt=20)
    breakout_strong_move_lookback: int = Field(default=10, ge=3, le=50)

    # Подтверждающие бары: strong=2 (для сильного движения), normal=1.
    breakout_confirm_bars_strong: int = Field(default=2, ge=1, le=5)
    breakout_confirm_bars_normal: int = Field(default=1, ge=1, le=5)

    # Опциональное volume-подтверждение (по умолчанию off — данных по M5 volume
    # в БД может не быть, или они не сопоставимы между источниками).
    breakout_use_volume_confirm: bool = Field(default=False)

    # M1-режим срабатывания Stop-ордера: "any" (любой M1 внутри M5) или
    # "strict" (только последний M1). "any" — методологически правильный
    # для висящего ордера, "strict" — только для сравнения.
    breakout_m1_mode: str = Field(default="any")

    # Отмена при усилении COMPRESSION: если энергия стала "сильнее"
    # (была normal → стала compression), Setup может быть уже неактуален.
    breakout_cancel_on_compression: bool = Field(default=True)

    # ---- False breakout pattern (S.2d: ЛП) ----
    # Хвост пробойного бара: >= fb_min_tail_ratio × range.
    # 0.25 — «четверть бара-хвост» минимум, иначе это не ЛП, а шум.
    fb_min_tail_ratio: float = Field(default=0.25, gt=0, lt=1)

    # Close должен вернуться за уровень на N (0 = любой возврат).
    fb_min_close_depth: float = Field(default=0.0, ge=0)

    # Следующий бар не обновил экстремум пробойного — подтверждение «нет импульса».
    fb_require_next_bar_no_extreme: bool = Field(default=False)

    # Stop-ордер: max(ticks*tick_size, pct*level) за уровнем (в сторону разворота).
    fb_stop_order_offset_ticks: int = Field(default=2, ge=0, le=20)
    fb_stop_order_offset_pct: float = Field(default=0.0002, gt=0, lt=0.01)

    # Отмена: цена ушла от уровня на N × calculated_stop.
    fb_cancel_distance: float = Field(default=2.0, gt=0, lt=10)

    # Время жизни Setup.
    fb_max_wait_bars: int = Field(default=12, ge=1, le=100)

    # Fallback: если технический стоп (за хвостом) > calculated_stop — используем
    # calculated_stop, НЕ пропускаем сделку (в отличие от S.2c).
    fb_stop_fallback_to_calculated: bool = Field(default=True)

    # Расчётный стоп: 0.2% от уровня.
    fb_calculated_stop_pct: float = Field(default=0.002, gt=0, lt=0.05)

    # ЛП после провалившейся аккумуляции (energy=accumulation/compression, но
    # пробой провалился) — разрешён.
    fb_allow_after_failed_accumulation: bool = Field(default=True)

    # Сложный ЛП (3+ бара) — по умолчанию выключен.
    fb_allow_complex: bool = Field(default=False)

    # M1-режим: "any" (любой M1) | "strict" (только последний).
    fb_m1_mode: str = Field(default="any")

    # ---- Rejection strategy: NEUTRAL fallback ----
    # If trend == NEUTRAL, allow trading in the direction of path_ratio
    # only when |path_ratio| >= this threshold. Without fallback, 13/19
    # days in June 2024 are NEUTRAL -> 0 patterns.
    system_neutral_path_min: float = Field(default=0.7, gt=0, lt=5)

    history_lookback_bars: int = Field(
        default=120,
        ge=20,
        le=1000,
        description="Max bars of history for level/key_point detection",
    )
