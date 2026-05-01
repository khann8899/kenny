"""Analyze entry lateness for completed trades.

For each trade, measures how many candles into the trend the entry occurred,
and bins WR/PnL by lateness to test 'we enter too late' hypothesis.
"""
import sys
import argparse
from pathlib import Path
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from backtest.strategy_vectorized import analyze_vectorized
from backtest.engine import load_1m, resample_to_15m


def compute_trend_streak(signals_df: pd.DataFrame) -> pd.Series:
    """For each candle, count consecutive candles where trend_up has been true.

    When trend_up flips False, streak resets to 0.
    """
    trend_up = signals_df["trend_up"].astype(int).values
    streak = np.zeros(len(trend_up), dtype=int)
    for i in range(1, len(trend_up)):
        streak[i] = streak[i - 1] + 1 if trend_up[i] else 0
    return pd.Series(streak, index=signals_df.index, name="trend_streak")


def compute_price_move_since_trend_start(df_15m: pd.DataFrame, signals_df: pd.DataFrame) -> pd.Series:
    """For each candle in an uptrend, compute % price move since trend started."""
    closes = df_15m["close"].values
    trend_up = signals_df["trend_up"].astype(int).values
    move_pct = np.zeros(len(closes))
    trend_start_price = closes[0]
    for i in range(1, len(closes)):
        if trend_up[i] and not trend_up[i - 1]:
            trend_start_price = closes[i]  # trend just started
        if trend_up[i]:
            move_pct[i] = (closes[i] - trend_start_price) / trend_start_price * 100
        else:
            move_pct[i] = 0
    return pd.Series(move_pct, index=df_15m.index, name="move_since_trend_pct")


def find_latest_csv(label: str) -> Path:
    """Find most recent CSV with given label suffix."""
    results = Path(__file__).parent / "results"
    matches = sorted(results.glob(f"trades_*_{label}.csv"))
    if not matches:
        raise FileNotFoundError(f"No CSV found with label '{label}'")
    return matches[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="long_rr_1.4", help="CSV label to analyze")
    ap.add_argument("--params", action="append", default=[],
                    help="Override params used to recompute signals (key=value)")
    args = ap.parse_args()

    # Parse param overrides (need same params as the run that produced the CSV)
    overrides = {}
    for item in args.params:
        k, v = item.split("=", 1)
        try:
            fv = float(v)
            overrides[k] = int(fv) if fv.is_integer() and "." not in v else fv
        except ValueError:
            overrides[k] = v
    # Default to long_only + R:R 1.4 to match the CSV we're analyzing
    if not overrides:
        overrides = {"trade_direction": "long_only", "rr_ratio": 1.4}

    csv_path = find_latest_csv(args.label)
    print(f"Loading trades from: {csv_path.name}")
    trades = pd.read_csv(csv_path, parse_dates=["signal_ts", "entry_ts", "exit_ts"])
    for col in ["signal_ts", "entry_ts", "exit_ts"]:
        if trades[col].dt.tz is None:
            trades[col] = trades[col].dt.tz_localize("UTC")
    print(f"  {len(trades):,} trades loaded")

    print("Recomputing signals to get trend context...")
    df_1m = load_1m()
    df_15m = resample_to_15m(df_1m)
    signals_df = analyze_vectorized(df_15m, params=overrides)

    print("Computing trend streak and move-since-start per candle...")
    signals_df["trend_streak"] = compute_trend_streak(signals_df)
    signals_df["move_pct"] = compute_price_move_since_trend_start(df_15m, signals_df)

    # Match each trade's signal_ts to a candle in signals_df and pull its trend_streak
    # signal_ts is timezone-aware UTC; signals_df.index is also UTC datetime
    sig_lookup = signals_df[["trend_streak", "move_pct"]]
    trades = trades.merge(
        sig_lookup, left_on="signal_ts", right_index=True, how="left"
    )

    if trades["trend_streak"].isna().any():
        n_missing = trades["trend_streak"].isna().sum()
        print(f"  WARNING: {n_missing} trades couldn't be matched to signals")
        trades = trades.dropna(subset=["trend_streak"])

    trades["trend_streak"] = trades["trend_streak"].astype(int)
    trades["is_win"] = (trades["net_pnl"] > 0).astype(int)

    # Bin by trend_streak (candles into the trend)
    print("\n" + "=" * 80)
    print("ENTRY LATENESS — by trend streak (candles since EMA21 crossed above EMA55)")
    print("=" * 80)
    bins = [0, 5, 10, 20, 40, 80, 99999]
    bin_labels = ["1-5", "6-10", "11-20", "21-40", "41-80", "80+"]
    trades["streak_bin"] = pd.cut(trades["trend_streak"], bins=bins, labels=bin_labels, right=True)

    print(f"{'Bin (candles)':<15} {'Trades':>7} {'WR':>7} {'Avg PnL':>10} {'Net PnL':>11} {'TP hit':>7} {'SL hit':>7}")
    print("-" * 80)
    for label in bin_labels:
        sub = trades[trades["streak_bin"] == label]
        if len(sub) == 0:
            continue
        wr = sub["is_win"].mean() * 100
        avg_pnl = sub["net_pnl"].mean()
        net_pnl = sub["net_pnl"].sum()
        tp = (sub["exit_reason"] == "TP").sum()
        sl = (sub["exit_reason"] == "SL").sum()
        print(f"{label:<15} {len(sub):>7,} {wr:>6.1f}% {avg_pnl:>+10.3f} {net_pnl:>+11.2f} {tp:>7,} {sl:>7,}")

    # Bin by % move from trend start
    print("\n" + "=" * 80)
    print("ENTRY LATENESS — by % price move since trend started")
    print("=" * 80)
    move_bins = [-0.01, 0.5, 1.0, 2.0, 4.0, 8.0, 100.0]
    move_labels = ["0-0.5%", "0.5-1%", "1-2%", "2-4%", "4-8%", "8%+"]
    trades["move_bin"] = pd.cut(trades["move_pct"], bins=move_bins, labels=move_labels, right=True)

    print(f"{'Move %':<15} {'Trades':>7} {'WR':>7} {'Avg PnL':>10} {'Net PnL':>11} {'TP hit':>7} {'SL hit':>7}")
    print("-" * 80)
    for label in move_labels:
        sub = trades[trades["move_bin"] == label]
        if len(sub) == 0:
            continue
        wr = sub["is_win"].mean() * 100
        avg_pnl = sub["net_pnl"].mean()
        net_pnl = sub["net_pnl"].sum()
        tp = (sub["exit_reason"] == "TP").sum()
        sl = (sub["exit_reason"] == "SL").sum()
        print(f"{label:<15} {len(sub):>7,} {wr:>6.1f}% {avg_pnl:>+10.3f} {net_pnl:>+11.2f} {tp:>7,} {sl:>7,}")

    # Direct comparison: TP vs SL trades — what's their average lateness?
    print("\n" + "=" * 80)
    print("TP vs SL — average entry lateness")
    print("=" * 80)
    tp_trades = trades[trades["exit_reason"] == "TP"]
    sl_trades = trades[trades["exit_reason"] == "SL"]
    print(f"TP-hit trades ({len(tp_trades):,}): avg streak {tp_trades['trend_streak'].mean():.1f} candles, "
          f"avg move {tp_trades['move_pct'].mean():.2f}%")
    print(f"SL-hit trades ({len(sl_trades):,}): avg streak {sl_trades['trend_streak'].mean():.1f} candles, "
          f"avg move {sl_trades['move_pct'].mean():.2f}%")
    print(f"Median streak — TP: {tp_trades['trend_streak'].median():.0f}, SL: {sl_trades['trend_streak'].median():.0f}")
    print(f"Median move   — TP: {tp_trades['move_pct'].median():.2f}%, SL: {sl_trades['move_pct'].median():.2f}%")
    print("=" * 80)


if __name__ == "__main__":
    main()
