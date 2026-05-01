"""Analyze trend strength and higher-timeframe alignment at trade entry.

For each completed trade, computes:
  - EMA21-vs-EMA55 gap % at signal time (trend strength)
  - 4h EMA50 direction at signal time (higher-timeframe alignment)
Bins trades by each metric and reports WR + PnL per bin.
"""
import sys
import argparse
from pathlib import Path
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from backtest.strategy_vectorized import analyze_vectorized
from backtest.engine import load_1m, resample_to_15m
from bot.strategy import compute_ema


def find_latest_csv(label: str) -> Path:
    results = Path(__file__).parent / "results"
    matches = sorted(results.glob(f"trades_*_{label}.csv"))
    if not matches:
        raise FileNotFoundError(f"No CSV found with label '{label}'")
    return matches[-1]


def parse_overrides(items: list[str]) -> dict:
    out = {}
    for item in items or []:
        k, v = item.split("=", 1)
        try:
            fv = float(v)
            out[k] = int(fv) if fv.is_integer() and "." not in v else fv
        except ValueError:
            out[k] = v
    return out


def print_bin_table(trades: pd.DataFrame, bin_col: str, bin_order: list, header: str):
    print("\n" + "=" * 90)
    print(header)
    print("=" * 90)
    print(f"{'Bin':<18} {'Trades':>7} {'WR':>7} {'Avg PnL':>10} {'Net PnL':>11} {'TP hit':>7} {'SL hit':>7}")
    print("-" * 90)
    for label in bin_order:
        sub = trades[trades[bin_col] == label]
        if len(sub) == 0:
            continue
        wr = (sub["net_pnl"] > 0).mean() * 100
        avg_pnl = sub["net_pnl"].mean()
        net_pnl = sub["net_pnl"].sum()
        tp = (sub["exit_reason"] == "TP").sum()
        sl = (sub["exit_reason"] == "SL").sum()
        print(f"{label:<18} {len(sub):>7,} {wr:>6.1f}% {avg_pnl:>+10.3f} {net_pnl:>+11.2f} {tp:>7,} {sl:>7,}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="long_rr_1.4")
    ap.add_argument("--params", action="append", default=[])
    args = ap.parse_args()

    overrides = parse_overrides(args.params)
    if not overrides:
        overrides = {"trade_direction": "long_only", "rr_ratio": 1.4}

    csv_path = find_latest_csv(args.label)
    print(f"Loading: {csv_path.name}")
    trades = pd.read_csv(csv_path, parse_dates=["signal_ts", "entry_ts", "exit_ts"])
    for col in ["signal_ts", "entry_ts", "exit_ts"]:
        if trades[col].dt.tz is None:
            trades[col] = trades[col].dt.tz_localize("UTC")
    print(f"  {len(trades):,} trades")

    print("Loading data + computing signals...")
    df_1m = load_1m()
    df_15m = resample_to_15m(df_1m)
    signals_df = analyze_vectorized(df_15m, params=overrides)

    # Diagnostic A: EMA gap % at signal time
    signals_df["ema_gap_pct"] = (signals_df["ema21"] - signals_df["ema55"]).abs() / df_15m["close"] * 100

    # Diagnostic B: 4h EMA50 trend direction
    print("Computing 4h higher-timeframe trend...")
    df_4h = df_1m.resample("4h").agg({
        "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
    }).dropna()
    df_4h["ema50_4h"] = compute_ema(df_4h["close"], 50)
    df_4h["ema50_rising"] = df_4h["ema50_4h"] > df_4h["ema50_4h"].shift(1)

    # For each 15m candle, find the most recent 4h candle and pull its ema50_rising
    # Use merge_asof for fast nearest-backward lookup
    htf_lookup = df_4h[["ema50_rising"]].reset_index().rename(columns={"timestamp": "ts_4h"})
    sig_15m = signals_df[["ema_gap_pct"]].reset_index().rename(columns={"timestamp": "ts_15m"})
    sig_15m = sig_15m.sort_values("ts_15m")
    htf_lookup = htf_lookup.sort_values("ts_4h")
    merged = pd.merge_asof(
        sig_15m, htf_lookup,
        left_on="ts_15m", right_on="ts_4h",
        direction="backward",
    )
    merged = merged.set_index("ts_15m")[["ema_gap_pct", "ema50_rising"]]

    # Match each trade's signal_ts to merged
    trades = trades.merge(merged, left_on="signal_ts", right_index=True, how="left")
    n_missing = trades["ema_gap_pct"].isna().sum()
    if n_missing:
        print(f"  WARNING: {n_missing} trades couldn't match — dropping")
        trades = trades.dropna(subset=["ema_gap_pct", "ema50_rising"])

    # Diagnostic A: bin by EMA gap %
    gap_bins = [0, 0.1, 0.2, 0.3, 0.5, 0.8, 1.5, 100.0]
    gap_labels = ["0-0.1%", "0.1-0.2%", "0.2-0.3%", "0.3-0.5%", "0.5-0.8%", "0.8-1.5%", "1.5%+"]
    trades["gap_bin"] = pd.cut(trades["ema_gap_pct"], bins=gap_bins, labels=gap_labels, right=True)
    print_bin_table(trades, "gap_bin", gap_labels,
                    "DIAGNOSTIC A — Trend strength (EMA21-EMA55 gap % at entry)")

    # Diagnostic B: bin by 4h EMA50 direction
    trades["htf_aligned"] = trades["ema50_rising"].map({True: "Aligned (4h up)", False: "Counter (4h down)"})
    print_bin_table(trades, "htf_aligned", ["Aligned (4h up)", "Counter (4h down)"],
                    "DIAGNOSTIC B — Higher-timeframe alignment (4h EMA50 direction)")

    # Combo: gap × HTF alignment, just the cells with enough trades
    print("\n" + "=" * 90)
    print("COMBO — EMA gap × 4h alignment (cells with 30+ trades)")
    print("=" * 90)
    print(f"{'Gap × HTF':<35} {'Trades':>7} {'WR':>7} {'Avg PnL':>10} {'Net PnL':>11}")
    print("-" * 90)
    for gap in gap_labels:
        for htf in ["Aligned (4h up)", "Counter (4h down)"]:
            sub = trades[(trades["gap_bin"] == gap) & (trades["htf_aligned"] == htf)]
            if len(sub) < 30:
                continue
            wr = (sub["net_pnl"] > 0).mean() * 100
            avg_pnl = sub["net_pnl"].mean()
            net_pnl = sub["net_pnl"].sum()
            label = f"{gap} × {htf}"
            print(f"{label:<35} {len(sub):>7,} {wr:>6.1f}% {avg_pnl:>+10.3f} {net_pnl:>+11.2f}")
    print("=" * 90)


if __name__ == "__main__":
    main()
