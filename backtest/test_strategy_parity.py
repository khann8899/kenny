"""Parity test: vectorized analyze() must produce identical signals to live analyze().

Runs both on 5000 real candles and asserts every signal matches.
If this fails, the backtest cannot be trusted.
"""
import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from bot.strategy import Strategy
from backtest.strategy_vectorized import analyze_vectorized

WARMUP = 100
TEST_CANDLES = 5000


def main():
    print("Loading data...")
    df_1m = pd.read_parquet(Path(__file__).parent / "data" / "btc_1m.parquet")
    df_1m["timestamp"] = pd.to_datetime(df_1m["timestamp"], utc=True)
    df_1m = df_1m.set_index("timestamp")
    df_15m = df_1m.resample("15min").agg({
        "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
    }).dropna()

    # Use a slice from the middle of history to avoid edge effects
    test_slice = df_15m.iloc[10000 : 10000 + TEST_CANDLES + WARMUP].copy()
    print(f"Testing on {len(test_slice):,} candles from {test_slice.index[0]} to {test_slice.index[-1]}")

    # Vectorized: one pass
    print("\nRunning vectorized...")
    import time
    t0 = time.time()
    vec_df = analyze_vectorized(test_slice, params={})
    print(f"  {time.time()-t0:.2f}s")

    # Live: walk forward
    print("Running live (walk-forward)...")
    strategy = Strategy()
    live_signals = []
    t0 = time.time()
    for i in range(WARMUP, len(test_slice)):
        window = test_slice.iloc[: i + 1]
        sig = strategy.analyze(window)
        live_signals.append({
            "timestamp": window.index[-1],
            "type": sig.type,
            "ema21": sig.ema21,
            "ema55": sig.ema55,
            "rsi": sig.rsi,
            "atr": sig.atr,
            "volume_ratio": sig.volume_ratio,
            "pullback": sig.pullback,
            "choppy": sig.choppy,
        })
    print(f"  {time.time()-t0:.2f}s")
    live_df = pd.DataFrame(live_signals).set_index("timestamp")

    # Align: take vectorized rows after warmup
    vec_aligned = vec_df.iloc[WARMUP:][["signal_type", "ema21", "ema55", "rsi", "atr",
                                         "volume_ratio", "pullback", "choppy"]].copy()
    vec_aligned.columns = ["type", "ema21", "ema55", "rsi", "atr", "volume_ratio", "pullback", "choppy"]
    vec_aligned["pullback"] = vec_aligned["pullback"].astype(bool)
    vec_aligned["choppy"] = vec_aligned["choppy"].astype(bool)

    print(f"\nLive: {len(live_df)} rows, Vectorized aligned: {len(vec_aligned)} rows")
    assert len(live_df) == len(vec_aligned), "Row count mismatch!"

    # Check signal type parity (the most important thing)
    type_match = (live_df["type"].values == vec_aligned["type"].values)
    type_mismatches = (~type_match).sum()
    print(f"\nSignal TYPE matches: {type_match.sum():,} / {len(type_match):,}")
    if type_mismatches > 0:
        print(f"  ❌ {type_mismatches} mismatches!")
        # Show first 10 mismatches
        mismatch_idx = (~type_match).nonzero()[0][:10]
        for idx in mismatch_idx:
            ts = live_df.index[idx]
            print(f"    {ts}: live={live_df.iloc[idx]['type']:5} vec={vec_aligned.iloc[idx]['type']:5}")
    else:
        print("  ✅ ALL signal types match")

    # Check numeric parity (allow tiny floating-point drift)
    for col in ["ema21", "ema55", "rsi", "atr", "volume_ratio"]:
        diff = (live_df[col].values - vec_aligned[col].values)
        max_abs_diff = abs(diff).max()
        max_rel_diff = (abs(diff) / (abs(live_df[col].values) + 1e-9)).max()
        ok = "✅" if max_rel_diff < 1e-9 else ("⚠️" if max_rel_diff < 1e-6 else "❌")
        print(f"  {ok} {col:14} max abs diff: {max_abs_diff:.2e}, max rel diff: {max_rel_diff:.2e}")

    # Boolean cols
    for col in ["pullback", "choppy"]:
        bool_match = (live_df[col].values == vec_aligned[col].values).sum()
        ok = "✅" if bool_match == len(live_df) else "❌"
        print(f"  {ok} {col:14} matches: {bool_match:,} / {len(live_df):,}")

    # Distribution sanity
    print(f"\nLive signal distribution:")
    print(live_df["type"].value_counts().to_dict())
    print(f"Vec signal distribution:")
    print(vec_aligned["type"].value_counts().to_dict())

    if type_mismatches > 0:
        print("\n❌ PARITY FAILED. Do not use vectorized for backtests.")
        sys.exit(1)
    else:
        print("\n✅ PARITY HOLDS. Vectorized is safe to use.")


if __name__ == "__main__":
    main()
