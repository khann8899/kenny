"""Profile a small slice of the engine to find the bottleneck."""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from bot.strategy import Strategy

print("Loading 1m data...")
t0 = time.time()
df_1m = pd.read_parquet(Path(__file__).parent / "data" / "btc_1m.parquet")
df_1m["timestamp"] = pd.to_datetime(df_1m["timestamp"], utc=True)
df_1m = df_1m.set_index("timestamp")
print(f"  {time.time()-t0:.2f}s, {len(df_1m):,} rows")

print("Resampling to 15m...")
t0 = time.time()
df_15m = df_1m.resample("15min").agg({
    "open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum",
}).dropna()
print(f"  {time.time()-t0:.2f}s, {len(df_15m):,} rows")

strategy = Strategy()

# Time 1000 candles, full slice (no windowing)
print("\nTest A: 1000 candles, full slice (df.iloc[:i+1])")
t0 = time.time()
for i in range(100, 1100):
    window = df_15m.iloc[: i + 1]
    signal = strategy.analyze(window)
elapsed = time.time() - t0
print(f"  {elapsed:.2f}s for 1000 candles ({elapsed:.2f}ms/call)")
print(f"  Projected for {len(df_15m):,} candles: {elapsed * len(df_15m) / 1000 / 60:.1f} minutes")

# Time 1000 candles, windowed
print("\nTest B: 1000 candles, 200-row window")
t0 = time.time()
for i in range(100, 1100):
    window = df_15m.iloc[max(0, i - 199): i + 1]
    signal = strategy.analyze(window)
elapsed = time.time() - t0
print(f"  {elapsed:.2f}s for 1000 candles ({elapsed:.2f}ms/call)")
print(f"  Projected for {len(df_15m):,} candles: {elapsed * len(df_15m) / 1000 / 60:.1f} minutes")

# Time analyze() in isolation
print("\nTest C: strategy.analyze() alone, 1000 calls on same 200-row window")
window = df_15m.iloc[10000:10200]
t0 = time.time()
for _ in range(1000):
    signal = strategy.analyze(window)
elapsed = time.time() - t0
print(f"  {elapsed:.2f}s for 1000 calls ({elapsed:.2f}ms/call)")
