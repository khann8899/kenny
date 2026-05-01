"""Backtest engine — Session 3: full fill simulation.

Replays historical 1m candles through vectorized strategy, simulates entries
and exits with realistic fills, fees, slippage, and cooldown.
Outputs trades to CSV and prints summary.
"""
import sys
import time
import argparse
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from bot.strategy import Strategy
from bot.risk import RiskManager
from backtest.strategy_vectorized import analyze_vectorized

WARMUP_CANDLES = 100
COOLDOWN_SECONDS = 45 * 60
FEE_RATE = 0.0004           # 0.04% per side, Binance Futures taker
SLIPPAGE_BPS = 3            # 3 basis points = 0.03%
RESULTS_DIR = Path(__file__).parent / "results"


def load_1m() -> pd.DataFrame:
    path = Path(__file__).parent / "data" / "btc_1m.parquet"
    df = pd.read_parquet(path)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    return df.set_index("timestamp")


def resample_to_15m(df_1m: pd.DataFrame) -> pd.DataFrame:
    return df_1m.resample("15min").agg({
        "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
    }).dropna()


def simulate_exit_np(highs, lows, closes, timestamps, start_idx: int, side: str, sl: float, tp: float):
    """Numpy-based exit walk. Operates on pre-extracted arrays for speed.

    Returns (exit_price, exit_reason, exit_idx).
    Conservative: if both SL and TP touched in same candle, SL fires first.
    """
    n = len(highs)
    if side == "LONG":
        for i in range(start_idx, n):
            if lows[i] <= sl:
                return sl, "SL", i
            if highs[i] >= tp:
                return tp, "TP", i
    else:  # SHORT
        for i in range(start_idx, n):
            if highs[i] >= sl:
                return sl, "SL", i
            if lows[i] <= tp:
                return tp, "TP", i
    # Edge case: trade entered at very end of data
    return closes[n-1], "TIMEOUT", n-1


def run_backtest(
    df_1m: pd.DataFrame,
    signals_df: pd.DataFrame,
    strategy: Strategy,
    risk: RiskManager,
    start_balance: float,
    leverage: int,
) -> pd.DataFrame:
    """Walk through 15m signals, simulate trades using numpy for speed."""
    # Pre-extract 1m arrays once
    timestamps_1m = df_1m.index.values  # numpy datetime64 array
    opens_1m = df_1m["open"].values
    highs_1m = df_1m["high"].values
    lows_1m = df_1m["low"].values
    closes_1m = df_1m["close"].values

    balance = start_balance
    trades = []
    last_signal_type = "FLAT"
    last_close_idx: int | None = None  # 1m index of last exit

    sig_after_warmup = signals_df.iloc[WARMUP_CANDLES:]
    sig_timestamps = sig_after_warmup.index.values
    sig_types = sig_after_warmup["signal_type"].values
    sig_atrs = sig_after_warmup["atr"].values
    total_candles = len(sig_after_warmup)
    progress_step = max(total_candles // 20, 1)
    import time as _t
    _start = _t.time()

    cooldown_ns = np.timedelta64(COOLDOWN_SECONDS, "s")
    fifteen_min_ns = np.timedelta64(15, "m")

    for candle_idx in range(total_candles):
        if (candle_idx + 1) % progress_step == 0:
            pct = (candle_idx + 1) / total_candles * 100
            elapsed = _t.time() - _start
            eta = elapsed / (candle_idx + 1) * (total_candles - candle_idx - 1)
            print(f"  {pct:5.1f}% | {candle_idx+1:,}/{total_candles:,} candles | "
                  f"{len(trades)} trades | bal ${balance:,.2f} | "
                  f"elapsed {elapsed:.0f}s | eta {eta:.0f}s", flush=True)

        signal_type = sig_types[candle_idx]
        ts_15m = sig_timestamps[candle_idx]

        # Cooldown check
        in_cooldown = False
        if last_close_idx is not None:
            last_close_ts = timestamps_1m[last_close_idx]
            in_cooldown = (ts_15m - last_close_ts) < cooldown_ns

        is_new_signal = signal_type != last_signal_type
        last_signal_type = signal_type

        if signal_type == "FLAT" or in_cooldown or not is_new_signal:
            continue

        # Find entry: first 1m candle AFTER this 15m candle's close
        candle_close_time = ts_15m + fifteen_min_ns
        entry_idx = np.searchsorted(timestamps_1m, candle_close_time, side="right")
        if entry_idx >= len(timestamps_1m):
            break

        raw_entry = opens_1m[entry_idx]
        slip = raw_entry * SLIPPAGE_BPS / 10000
        entry_price = raw_entry + slip if signal_type == "LONG" else raw_entry - slip

        atr = sig_atrs[candle_idx]
        sl, tp = strategy.calculate_sl_tp(entry_price, signal_type, atr)
        size = risk.calculate_position_size(
            balance=balance, entry=entry_price, stop_loss=sl,
            leverage=leverage, risk_pct=strategy.risk_pct,
        )

        if size <= 0 or not risk.validate_trade(balance, size, entry_price, leverage):
            continue

        exit_price, exit_reason, exit_idx = simulate_exit_np(
            highs_1m, lows_1m, closes_1m, timestamps_1m,
            entry_idx, signal_type, sl, tp,
        )

        if signal_type == "LONG":
            gross_pnl = (exit_price - entry_price) * size
        else:
            gross_pnl = (entry_price - exit_price) * size

        entry_notional = entry_price * size
        exit_notional = exit_price * size
        fees = (entry_notional + exit_notional) * FEE_RATE
        net_pnl = gross_pnl - fees
        balance += net_pnl

        entry_ts = timestamps_1m[entry_idx]
        exit_ts = timestamps_1m[exit_idx]
        duration_min = int((exit_ts - entry_ts) / np.timedelta64(1, "m"))

        trades.append({
            "signal_ts": pd.Timestamp(ts_15m),
            "entry_ts": pd.Timestamp(entry_ts),
            "exit_ts": pd.Timestamp(exit_ts),
            "side": signal_type,
            "entry": round(entry_price, 2),
            "exit": round(exit_price, 2),
            "sl": round(sl, 2),
            "tp": round(tp, 2),
            "size": round(size, 4),
            "exit_reason": exit_reason,
            "gross_pnl": round(gross_pnl, 4),
            "fees": round(fees, 4),
            "net_pnl": round(net_pnl, 4),
            "balance_after": round(balance, 4),
            "duration_min": duration_min,
        })

        last_close_idx = exit_idx

    return pd.DataFrame(trades)


def _stats_block(trades: pd.DataFrame, label: str, start_bal: float | None = None):
    n = len(trades)
    if n == 0:
        print(f"{label}: no trades")
        return
    longs = trades[trades["side"] == "LONG"]
    shorts = trades[trades["side"] == "SHORT"]
    long_wr = (longs["net_pnl"] > 0).sum() / len(longs) * 100 if len(longs) else 0
    short_wr = (shorts["net_pnl"] > 0).sum() / len(shorts) * 100 if len(shorts) else 0
    overall_wr = (trades["net_pnl"] > 0).sum() / n * 100
    net = trades["net_pnl"].sum()
    fees = trades["fees"].sum()
    gross = trades["gross_pnl"].sum()
    if start_bal is not None:
        end_bal = start_bal + net
        roi = (end_bal / start_bal - 1) * 100
        print(f"{label:14} | trades: {n:>5,} | L: {len(longs):>4,}({long_wr:>4.1f}%) "
              f"S: {len(shorts):>4,}({short_wr:>4.1f}%) | WR: {overall_wr:>4.1f}% | "
              f"gross ${gross:>+8.2f} fees ${fees:>7.2f} | net ${net:>+8.2f} | ROI {roi:>+6.1f}%")
    else:
        print(f"{label:14} | trades: {n:>5,} | L: {len(longs):>4,}({long_wr:>4.1f}%) "
              f"S: {len(shorts):>4,}({short_wr:>4.1f}%) | WR: {overall_wr:>4.1f}% | "
              f"gross ${gross:>+8.2f} fees ${fees:>7.2f} | net ${net:>+8.2f}")


def print_summary(trades: pd.DataFrame, start_balance: float, leverage: int):
    n = len(trades)
    if n == 0:
        print("No trades executed.")
        return

    final_balance = trades["balance_after"].iloc[-1]
    sl_count = (trades["exit_reason"] == "SL").sum()
    tp_count = (trades["exit_reason"] == "TP").sum()

    print("\n" + "=" * 100)
    print("BACKTEST SUMMARY")
    print("=" * 100)
    print(f"Period:   {trades['entry_ts'].min()} → {trades['exit_ts'].max()}")
    print(f"Settings: ${start_balance} start, {leverage}x leverage")
    print(f"Exits:    SL {sl_count:,} | TP {tp_count:,} | avg duration {trades['duration_min'].mean():.0f} min")
    print()
    _stats_block(trades, "OVERALL", start_balance)
    print()
    print("By year:")
    trades_with_year = trades.copy()
    trades_with_year["year"] = pd.to_datetime(trades_with_year["entry_ts"]).dt.year
    for year in sorted(trades_with_year["year"].unique()):
        year_trades = trades_with_year[trades_with_year["year"] == year]
        # Per-year start balance = balance before first trade of that year
        first_idx = year_trades.index[0]
        if first_idx == trades.index[0]:
            year_start = start_balance
        else:
            year_start = trades.loc[first_idx - 1, "balance_after"]
        _stats_block(year_trades, f"  {year}", year_start)
    print("=" * 100)


def parse_param_overrides(items: list[str]) -> dict:
    """Parse CLI --param overrides like rr_ratio=1.4 trade_direction=long_only."""
    out = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"--param must be key=value, got: {item}")
        k, v = item.split("=", 1)
        # Try to coerce to float, then int, else keep string
        try:
            fv = float(v)
            out[k] = int(fv) if fv.is_integer() and "." not in v else fv
        except ValueError:
            out[k] = v
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--balance", type=float, default=1000.0)
    ap.add_argument("--leverage", type=int, default=5)
    ap.add_argument("--param", action="append", default=[],
                    help="Strategy param override, e.g. --param rr_ratio=1.4 --param trade_direction=long_only")
    ap.add_argument("--label", default="", help="Label for the output CSV filename")
    args = ap.parse_args()

    overrides = parse_param_overrides(args.param)

    print("Loading 1m data...")
    df_1m = load_1m()
    print(f"  {len(df_1m):,} 1m candles")

    print("Resampling to 15m...")
    df_15m = resample_to_15m(df_1m)
    print(f"  {len(df_15m):,} 15m candles")

    # Precompute 4h higher-timeframe trend (4h EMA50 rising = uptrend)
    print("Computing 4h higher-timeframe trend...")
    from bot.strategy import compute_ema as _compute_ema
    df_4h = df_1m.resample("4h").agg({
        "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
    }).dropna()
    df_4h["ema50_4h"] = _compute_ema(df_4h["close"], 50)
    df_4h["htf_uptrend"] = df_4h["ema50_4h"] > df_4h["ema50_4h"].shift(1)
    # Forward-fill 4h trend onto 15m grid (each 15m candle inherits most-recent-completed 4h trend)
    htf_on_15m = df_4h["htf_uptrend"].reindex(df_15m.index, method="ffill")
    df_15m = df_15m.copy()
    df_15m["htf_uptrend"] = htf_on_15m.fillna(False)

    print(f"Computing signals (vectorized) with overrides: {overrides or '(defaults)'}")
    t0 = time.time()
    signals_df = analyze_vectorized(df_15m, params=overrides)
    print(f"  {time.time()-t0:.2f}s")

    strategy = Strategy(params=overrides)
    risk = RiskManager(max_leverage=100)

    print(f"\nSimulating trades (start ${args.balance}, {args.leverage}x leverage)...")
    t0 = time.time()
    trades = run_backtest(
        df_1m, signals_df, strategy, risk,
        start_balance=args.balance, leverage=args.leverage,
    )
    print(f"  {time.time()-t0:.1f}s, {len(trades):,} trades")

    RESULTS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    label_suffix = f"_{args.label}" if args.label else ""
    csv_path = RESULTS_DIR / f"trades_{timestamp}{label_suffix}.csv"
    trades.to_csv(csv_path, index=False)
    print(f"  Saved to: {csv_path}")

    print_summary(trades, args.balance, args.leverage)


if __name__ == "__main__":
    main()
