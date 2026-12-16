"""Relaxed filter profile for Gerchik strategies.

Purpose: widen the signal funnel to check whether baseline filters
were too strict (S.2e.2 showed 0 meaningful out of 63, but on a
broken base — fix P.3 changed trade count 13 → 121 per combo).

NOT a replacement for GerchikConfig defaults — an alternative profile
to A/B test. Use via `--profile relaxed` in grid_gerchik_baseline.py.

Loosened filters (vs GerchikConfig defaults):
- min_level_score:         5 → 3       (more levels, more signals)
- room_to_move_mult:       4 → 3       (less strict TP room)
- tolerance_bpu1_ticks:    2 → 3       (more БПУ1 found on M5)
- move_to_breakeven_rr:    1 → 1.5     (breakeven less premature)
- atr_filter_threshold:    0.75 → 0.50 (S.2e.3b: path-фильтр, главное горлышко rejection)
- system_neutral_path_min: 0.70 → 0.45 (S.2e.3b: trend-фильтр, главное горлышко breakout)
- fb_min_tail_ratio:       0.25 → 0.15 (more false-breakout setups)
- breakout_tail_thresh:    0.5 → 0.7   (fewer fallbacks)
- energy_accumulation:     0.6 → 0.5   (easier accumulation)
- energy_distribution:     0.4 → 0.3   (easier distribution)
"""

RELAXED_OVERRIDES: dict = {
    "min_level_score": 3,
    "room_to_move_multiplier": 3.0,
    "tolerance_bpu1_ticks": 3,
    "move_to_breakeven_after_rr": 1.5,
    "atr_filter_threshold": 0.65,  # откат: 0.50 → 0.65 (S.2e.3b failed)
    # system_neutral_path_min: 0.45 — УДАЛЕНО (S.2e.3b failed)
    "fb_min_tail_ratio": 0.15,
    "breakout_tail_threshold": 0.7,
    "energy_accumulation_pct": 0.5,
    "energy_distribution_pct": 0.3,
}
