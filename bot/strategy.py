import pandas as pd
from dataclasses import dataclass
from typing import Literal, Optional
import logging

logger = logging.getLogger(__name__)
SignalType = Literal["LONG", "SHORT", "FLAT"]

@dataclass
class Signal:
    type: SignalType
    reason: str
    ema21: float
    ema55: float
    rsi: float
    atr: float
    volume_ratio: float
    pullback: bool
    choppy: bool
    conditions: dict

def compute_ema(series, period):
    return series.ewm(span=period, adjust=False).mean()

def compute_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(span=period, adjust=False).mean()
    avg_loss = loss.ewm(span=period, adjust=False).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def compute_atr(df, period=14):
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift()).abs()
    low_close = (df["low"] - df["close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.ewm(span=period, adjust=False).mean()

class Strategy:
    def __init__(self, params=None):
        self.update_params(params or {})

    def update_params(self, params):
        self.ema_fast = int(params.get("ema_fast", 21))
        self.ema_slow = int(params.get("ema_slow", 55))
        self.rsi_period = int(params.get("rsi_period", 14))
        self.rsi_overbought = float(params.get("rsi_overbought", 75.0))
        self.rsi_oversold = float(params.get("rsi_oversold", 25.0))
        self.volume_multiplier = float(params.get("volume_multiplier", 1.1))
        self.atr_period = int(params.get("atr_period", 14))
        self.atr_sl_multiplier = float(params.get("atr_sl_multiplier", 1.2))
        self.rr_ratio = float(params.get("rr_ratio", 2.0))
        self.chop_threshold = float(params.get("chop_threshold", 0.15))
        self.volatility_pause_multiplier = float(params.get("volatility_pause_multiplier", 2.0))
        self.pullback_required = bool(params.get("pullback_required", False))
        self.pullback_atr_distance = float(params.get("pullback_atr_distance", 1.0))
        self.trade_direction = params.get("trade_direction", "both")
        self.risk_pct = float(params.get("risk_pct", 10.0))
        self.sl_mode = str(params.get("sl_mode", "atr"))
        self.sl_fixed_pct = float(params.get("sl_fixed_pct", 1.0))
        self.tp_mode = str(params.get("tp_mode", "rr"))
        self.tp_fixed_pct = float(params.get("tp_fixed_pct", 2.0))

    def get_params(self):
        return {
            "ema_fast": self.ema_fast, "ema_slow": self.ema_slow,
            "rsi_period": self.rsi_period, "rsi_overbought": self.rsi_overbought,
            "rsi_oversold": self.rsi_oversold, "volume_multiplier": self.volume_multiplier,
            "atr_period": self.atr_period, "atr_sl_multiplier": self.atr_sl_multiplier,
            "rr_ratio": self.rr_ratio, "chop_threshold": self.chop_threshold,
            "volatility_pause_multiplier": self.volatility_pause_multiplier,
            "pullback_required": self.pullback_required,
            "pullback_atr_distance": self.pullback_atr_distance,
            "trade_direction": self.trade_direction, "risk_pct": self.risk_pct,
            "sl_mode": self.sl_mode, "sl_fixed_pct": self.sl_fixed_pct,
            "tp_mode": self.tp_mode, "tp_fixed_pct": self.tp_fixed_pct,
        }

    def analyze(self, df):
        df = df.copy()
        df.loc[:, "ema21"] = compute_ema(df["close"], self.ema_fast)
        df.loc[:, "ema55"] = compute_ema(df["close"], self.ema_slow)
        df.loc[:, "rsi"] = compute_rsi(df["close"], self.rsi_period)
        df.loc[:, "atr"] = compute_atr(df, self.atr_period)
        df.loc[:, "vol_avg"] = df["volume"].rolling(20).mean()
        df.loc[:, "avg_atr"] = df["atr"].rolling(20).mean()

        latest = df.iloc[-1]
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]

        price = float(latest["close"])
        ema21 = float(latest["ema21"])
        ema55 = float(latest["ema55"])
        rsi = float(latest["rsi"])
        atr = float(latest["atr"])
        avg_atr = float(latest["avg_atr"])
        vol_avg = float(latest["vol_avg"]) if float(latest["vol_avg"]) > 0 else 1
        volume_ratio = float(latest["volume"]) / vol_avg
        prev_close = float(prev["close"])
        prev2_close = float(prev2["close"])

        ema_gap_pct = abs(ema21 - ema55) / price * 100
        choppy = bool(ema_gap_pct < self.chop_threshold)
        volatility_spike = bool(atr > (avg_atr * self.volatility_pause_multiplier))
        trend_up = bool(ema21 > ema55)
        trend_down = bool(ema21 < ema55)
        near_ema21 = bool(abs(price - ema21) < (atr * self.pullback_atr_distance))
        price_above = bool(price > ema21)
        price_below = bool(price < ema21)
        rsi_ok_long = bool(rsi < self.rsi_overbought)
        rsi_ok_short = bool(rsi > self.rsi_oversold)
        volume_ok = bool(volume_ratio >= self.volume_multiplier)

        if trend_up:
            pullback = bool(prev_close < prev2_close and price_above and near_ema21)
        elif trend_down:
            pullback = bool(prev_close > prev2_close and price_below and near_ema21)
        else:
            pullback = False

        conditions = {
            "trend": trend_up or trend_down,
            "price_side": price_above if trend_up else price_below,
            "rsi_ok": rsi_ok_long if trend_up else rsi_ok_short,
            "volume_ok": volume_ok,
            "pullback": pullback,
            "not_choppy": not choppy,
            "no_vol_spike": not volatility_spike,
        }

        if choppy:
            return Signal("FLAT", "Choppy — EMAs too close", ema21, ema55, rsi, atr, volume_ratio, pullback, True, conditions)
        if volatility_spike:
            return Signal("FLAT", "Volatility spike — paused", ema21, ema55, rsi, atr, volume_ratio, pullback, False, conditions)

        pullback_pass = (not self.pullback_required) or pullback
        can_long = self.trade_direction in ("both", "long_only")
        can_short = self.trade_direction in ("both", "short_only")

        if can_long and trend_up and price_above and rsi_ok_long and volume_ok and pullback_pass:
            return Signal("LONG", "All conditions met — long", ema21, ema55, rsi, atr, volume_ratio, pullback, False, conditions)
        if can_short and trend_down and price_below and rsi_ok_short and volume_ok and pullback_pass:
            return Signal("SHORT", "All conditions met — short", ema21, ema55, rsi, atr, volume_ratio, pullback, False, conditions)

        if (trend_up and not can_long) or (trend_down and not can_short):
            reason = f"{'Long' if trend_up else 'Short'} signals disabled"
        elif trend_up:
            if not volume_ok: reason = f"Waiting — volume {volume_ratio:.2f}x < {self.volume_multiplier}x"
            elif not rsi_ok_long: reason = f"RSI {rsi:.1f} overbought (>{self.rsi_overbought})"
            elif self.pullback_required and not pullback: reason = "Waiting — no pullback"
            else: reason = "Uptrend — monitoring"
        elif trend_down:
            if not volume_ok: reason = f"Waiting — volume {volume_ratio:.2f}x < {self.volume_multiplier}x"
            elif not rsi_ok_short: reason = f"RSI {rsi:.1f} oversold (<{self.rsi_oversold})"
            elif self.pullback_required and not pullback: reason = "Waiting — no pullback"
            else: reason = "Downtrend — monitoring"
        else:
            reason = "No clear trend"

        return Signal("FLAT", reason, ema21, ema55, rsi, atr, volume_ratio, pullback, False, conditions)

    def calculate_sl_tp(self, entry, signal_type, atr):
        direction = 1 if signal_type == "LONG" else -1
        sl_distance = entry * (self.sl_fixed_pct / 100) if self.sl_mode == "fixed" else atr * self.atr_sl_multiplier
        tp_distance = entry * (self.tp_fixed_pct / 100) if self.tp_mode == "fixed" else sl_distance * self.rr_ratio
        return round(entry - direction * sl_distance, 2), round(entry + direction * tp_distance, 2)
