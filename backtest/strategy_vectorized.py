"""Vectorized version of bot.strategy.Strategy.analyze().

Computes all signals for an entire OHLCV dataframe in one pass.
Must produce identical results to the live analyze() — guarded by test_strategy_parity.py.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from bot.strategy import compute_ema, compute_rsi, compute_atr


def analyze_vectorized(df: pd.DataFrame, params: dict | None = None) -> pd.DataFrame:
    """Compute signal for every candle. Returns df with added signal columns.

    Output columns added:
        ema21, ema55, rsi, atr, vol_avg, avg_atr, volume_ratio
        choppy, volatility_spike, trend_up, trend_down
        pullback, signal_type, reason
    """
    p = params or {}
    ema_fast = int(p.get("ema_fast", 21))
    ema_slow = int(p.get("ema_slow", 55))
    rsi_period = int(p.get("rsi_period", 14))
    rsi_overbought = float(p.get("rsi_overbought", 75.0))
    rsi_oversold = float(p.get("rsi_oversold", 25.0))
    volume_multiplier = float(p.get("volume_multiplier", 1.1))
    atr_period = int(p.get("atr_period", 14))
    chop_threshold = float(p.get("chop_threshold", 0.15))
    volatility_pause_multiplier = float(p.get("volatility_pause_multiplier", 2.0))
    pullback_required = bool(p.get("pullback_required", False))
    pullback_atr_distance = float(p.get("pullback_atr_distance", 1.0))
    trade_direction = p.get("trade_direction", "both")
    htf_filter = bool(p.get("htf_filter", False))

    out = df.copy()
    out["ema21"] = compute_ema(out["close"], ema_fast)
    out["ema55"] = compute_ema(out["close"], ema_slow)
    out["rsi"] = compute_rsi(out["close"], rsi_period)
    out["atr"] = compute_atr(out, atr_period)
    out["vol_avg"] = out["volume"].rolling(20).mean()
    out["avg_atr"] = out["atr"].rolling(20).mean()

    # vol_avg fallback: live code uses 1 if vol_avg <= 0
    vol_avg_safe = out["vol_avg"].where(out["vol_avg"] > 0, 1.0)
    out["volume_ratio"] = out["volume"] / vol_avg_safe

    price = out["close"]
    ema_gap_pct = (out["ema21"] - out["ema55"]).abs() / price * 100
    out["choppy"] = ema_gap_pct < chop_threshold
    out["volatility_spike"] = out["atr"] > (out["avg_atr"] * volatility_pause_multiplier)
    out["trend_up"] = out["ema21"] > out["ema55"]
    out["trend_down"] = out["ema21"] < out["ema55"]

    near_ema21 = (price - out["ema21"]).abs() < (out["atr"] * pullback_atr_distance)
    price_above = price > out["ema21"]
    price_below = price < out["ema21"]
    rsi_ok_long = out["rsi"] < rsi_overbought
    rsi_ok_short = out["rsi"] > rsi_oversold
    volume_ok = out["volume_ratio"] >= volume_multiplier

    # Pullback: live looks at prev (i-1) and prev2 (i-2) closes
    prev_close = price.shift(1)
    prev2_close = price.shift(2)
    pullback_up = (prev_close < prev2_close) & price_above & near_ema21
    pullback_down = (prev_close > prev2_close) & price_below & near_ema21
    out["pullback"] = np.where(out["trend_up"], pullback_up,
                       np.where(out["trend_down"], pullback_down, False))

    # Signal generation — replicate live logic exactly
    pullback_pass = (not pullback_required) | out["pullback"]
    can_long = trade_direction in ("both", "long_only")
    can_short = trade_direction in ("both", "short_only")

    # HTF filter: if enabled and the column exists, gate longs on 4h up, shorts on 4h down
    if htf_filter and "htf_uptrend" in out.columns:
        htf_up_ok = out["htf_uptrend"].astype(bool)
        htf_down_ok = ~htf_up_ok
    else:
        htf_up_ok = pd.Series(True, index=out.index)
        htf_down_ok = pd.Series(True, index=out.index)

    long_sig = (
        can_long & out["trend_up"] & price_above & rsi_ok_long & volume_ok & pullback_pass
        & ~out["choppy"] & ~out["volatility_spike"] & htf_up_ok
    )
    short_sig = (
        can_short & out["trend_down"] & price_below & rsi_ok_short & volume_ok & pullback_pass
        & ~out["choppy"] & ~out["volatility_spike"] & htf_down_ok
    )

    signal_type = pd.Series("FLAT", index=out.index, dtype=object)
    signal_type[long_sig] = "LONG"
    signal_type[short_sig & ~long_sig] = "SHORT"  # long takes priority if both somehow true
    out["signal_type"] = signal_type

    return out
