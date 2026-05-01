"""Download Binance Futures 1m BTCUSDT klines and save to Parquet.

Resumable: if data/btc_1m.parquet exists, fetches only new candles.
"""
import time
import argparse
from pathlib import Path
from datetime import datetime, timezone

import requests
import pandas as pd

BASE_URL = "https://fapi.binance.com/fapi/v1/klines"
SYMBOL = "BTCUSDT"
INTERVAL = "1m"
LIMIT = 1500
SLEEP_MS = 100

DATA_DIR = Path(__file__).parent / "data"
PARQUET_PATH = DATA_DIR / "btc_1m.parquet"

COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def fetch_chunk(start_ms: int, end_ms: int) -> list:
    """Fetch one batch of up to LIMIT klines starting at start_ms."""
    params = {
        "symbol": SYMBOL,
        "interval": INTERVAL,
        "startTime": start_ms,
        "endTime": end_ms,
        "limit": LIMIT,
    }
    r = requests.get(BASE_URL, params=params, timeout=10)
    r.raise_for_status()
    raw = r.json()
    # Binance kline format: [open_time, o, h, l, c, v, close_time, ...] — we keep first 6
    return [[k[0], float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5])] for k in raw]


def parse_date(s: str) -> int:
    """Parse YYYY-MM-DD or 'today' to milliseconds since epoch (UTC)."""
    if s == "today":
        dt = datetime.now(timezone.utc)
    else:
        dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def load_existing() -> pd.DataFrame | None:
    if PARQUET_PATH.exists():
        return pd.read_parquet(PARQUET_PATH)
    return None


def save(df: pd.DataFrame):
    DATA_DIR.mkdir(exist_ok=True)
    df.to_parquet(PARQUET_PATH, index=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023-01-01", help="YYYY-MM-DD")
    ap.add_argument("--end", default="today", help="YYYY-MM-DD or 'today'")
    args = ap.parse_args()

    end_ms = parse_date(args.end)
    existing = load_existing()

    if existing is not None and len(existing) > 0:
        last_ts = int(existing["timestamp"].max())
        start_ms = last_ts + 60_000  # next minute
        print(f"Resuming from {datetime.fromtimestamp(start_ms/1000, tz=timezone.utc)} "
              f"({len(existing):,} existing rows)")
    else:
        start_ms = parse_date(args.start)
        print(f"Fresh download from {args.start} to {args.end}")

    if start_ms >= end_ms:
        print("Already up to date.")
        return

    all_chunks = []
    cursor = start_ms
    request_count = 0
    start_time = time.time()

    while cursor < end_ms:
        chunk = fetch_chunk(cursor, end_ms)
        if not chunk:
            break
        all_chunks.extend(chunk)
        last_in_chunk = chunk[-1][0]
        cursor = last_in_chunk + 60_000
        request_count += 1

        if request_count % 50 == 0:
            elapsed = time.time() - start_time
            rate = request_count / elapsed
            print(f"  {request_count} requests, {len(all_chunks):,} rows, "
                  f"cursor={datetime.fromtimestamp(cursor/1000, tz=timezone.utc).date()}, "
                  f"{rate:.1f} req/s")

        time.sleep(SLEEP_MS / 1000)

    if not all_chunks:
        print("No new data.")
        return

    new_df = pd.DataFrame(all_chunks, columns=COLUMNS)
    new_df["timestamp"] = pd.to_datetime(new_df["timestamp"], unit="ms", utc=True)

    if existing is not None:
        existing["timestamp"] = pd.to_datetime(existing["timestamp"], utc=True)
        combined = pd.concat([existing, new_df], ignore_index=True)
        combined = combined.drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)
    else:
        combined = new_df.drop_duplicates(subset="timestamp").sort_values("timestamp").reset_index(drop=True)

    save(combined)
    elapsed = time.time() - start_time
    print(f"\nDone. {len(combined):,} total rows, {len(new_df):,} new. "
          f"{request_count} requests in {elapsed:.1f}s.")
    print(f"Range: {combined['timestamp'].min()} → {combined['timestamp'].max()}")
    print(f"Saved to: {PARQUET_PATH}")


if __name__ == "__main__":
    main()
