# Kenny — BTC/USDT Futures Trading Bot

A fully automated trading bot for Binance Perpetual Futures, built end-to-end as a learning project to test whether a retail trader can extract edge from technical-indicator-based strategies on liquid crypto markets.

**TL;DR — the answer is no, at least not with this strategy class.** This repo documents the bot, the rigorous backtesting that proved it, and what I learned along the way.

## What it does

- Live trading on Binance Futures via [ccxt](https://github.com/ccxt/ccxt)
- 15-minute timeframe, EMA21/55 crossover + RSI + volume + ATR-based exits
- WebSocket-based real-time price stream (~100ms exit detection) + REST fallback
- Multi-user web dashboard (React + FastAPI) with JWT auth and admin panel
- Public Telegram bot for signal broadcasts
- Position persistence across restarts (survives crashes)
- 1300x-faster vectorized backtester with bit-perfect parity to live execution

## Architecture
bot/                    Core trading logic
├── main.py             Bot loop, position management, WebSocket exit detection
├── strategy.py         Signal analysis (EMA/RSI/ATR/Volume)
├── exchange.py         Binance futures via ccxt
├── risk.py             Position sizing
├── auth.py             JWT auth, bcrypt
└── telegram_bot.py     Public broadcast bot
server/
└── ws_server.py        FastAPI + WebSocket + auth middleware
dashboard/              React/Vite frontend with WebSocket live updates
backtest/               Vectorized backtesting engine (the part I'm most proud of)
├── download.py         Pulls Binance 1m klines, dedupes, saves to Parquet
├── strategy_vectorized.py    Whole-dataset vectorized version of strategy.analyze()
├── test_strategy_parity.py   Bit-perfect parity test: vectorized vs live
├── engine.py           Fill simulation + walk-forward replay
├── analyze_lateness.py     Diagnostic: were entries too late? (turns out: no)
└── analyze_context.py      Diagnostic: HTF alignment + trend strength

## The backtesting story

I built Kenny over ~2 months and ran it live with real money for 3 weeks. Live results showed ~65% long win rate, which felt great. Then I built a backtesting engine to validate the strategy across 3 years of data.

**What the backtester revealed:**

The 65% live win rate was small-sample luck. True 3-year win rate at default settings: **31.6%**. Across 12 systematic backtests with parameter variations, the best result I could achieve was **-5.5% ROI over 3 years** — a strategy that loses money slightly slower than the baseline.

Specifically what I disproved:

| Hypothesis | Result |
|---|---|
| "We enter the trend too late" | **Wrong** — TP and SL trades had nearly identical entry lateness (median 43 vs 44 candles). Late entries weren't the problem. |
| "Higher R:R will help" | **Partial** — R:R 1.4 raised WR to 40% but added more trades, fees ate the gains |
| "Long-only is better" | **Right** — confirmed shorts have negative gross PnL on BTC over 3 years |
| "Higher-timeframe alignment matters" | **Right** — counter-trend trades had 31.5% WR vs 42.1% for aligned trades |

The combined "best" config (long-only + R:R 1.4 + chop_threshold=0.5 + 4h HTF filter + volume_multiplier=1.3) got the strategy to **gross-positive (+$90)** before fees, but fees ($145) still pushed it net-negative.

**What this proves:** EMA-crossover trend-following on liquid 15m BTC has near-zero structural edge for retail. The strategy isn't "broken" — it's just operating in a market efficient enough that this signal class doesn't pay enough to overcome fees.

## What I learned

1. **Validate edge before building infrastructure.** I spent 2 months building Kenny before backtesting. The backtester would have answered "does this work?" in a weekend.

2. **Live results from small samples lie.** A 3-week live win rate of 65% became 32% over 3 years. Statistical significance matters more than emotional confidence.

3. **Fees are not a footnote.** At Kenny's trade frequency, fees consumed 67% of starting capital over 3 years. Strategy design must account for fees from day one.

4. **Vectorize before iterating.** First backtest took 12 minutes per run. After vectorization with parity test: 1 second. Fast iteration is what made the 12 systematic experiments possible.

5. **Listen to data, not narrative.** When I observed "we enter the trend late, that's why we lose," I built a diagnostic to check. The data showed lateness was uncorrelated with outcome. The narrative was post-hoc rationalization.

6. **Some strategy classes have a ceiling.** No amount of parameter tuning makes EMA crossover profitable on liquid 15m BTC. Better to recognize the ceiling and pick a different problem than tune indefinitely.

## Running it

### Backtester (the most useful part)

```bash
git clone <this-repo>
cd kenny-v2
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Download 3 years of 1m BTC data (~2 minutes, ~50MB)
python3 -m backtest.download --start 2023-01-01 --end today

# Verify vectorized strategy matches live strategy bit-perfectly
python3 -m backtest.test_strategy_parity

# Run a backtest
python3 -m backtest.engine --label my_test \
    --param trade_direction=long_only \
    --param rr_ratio=1.4 \
    --param chop_threshold=0.5 \
    --param htf_filter=True
```

### Live bot

You probably shouldn't run this with real money — see the README's TL;DR. But if you want to anyway:

```bash
cp config.example.json config.json
# Edit config.json with your Binance API keys + Telegram bot token
export KENNY_SECRET_KEY="$(openssl rand -hex 32)"
python3 run.py
```

Default admin login: `khan` / `kenny2024` (change immediately after first login).

## Tech stack

- **Backend:** Python 3.10+, FastAPI, uvicorn, asyncio, websockets
- **Exchange:** ccxt (Binance Futures)
- **Frontend:** React 18 + Vite, custom CSS (Attack on Titan military theme)
- **Data:** Pandas + NumPy + Parquet for backtest data
- **Auth:** PyJWT + bcrypt
- **Hosting:** Google Cloud Platform VM (Asia East 1)

## Status

Kenny was retired in May 2026 after the backtester definitively showed the strategy class lacks edge. The infrastructure (backtester, dashboard, multi-user auth, etc.) was built well; the strategy itself was the wrong bet.

Future projects will apply the same engineering rigor to *structural* edge opportunities (arbitrage, listing detection, funding rate harvesting) rather than predictive ones.

## Acknowledgments

- Built with significant pair-programming help from Claude (Anthropic)
- Thematic inspiration: Attack on Titan
- Named after Captain Levi's squad mate (RIP Kenny Ackerman)
