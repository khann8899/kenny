import asyncio
import time
import logging
import json
import websockets
from typing import Optional
from dataclasses import dataclass, asdict

from bot.exchange import BinanceFutures
from bot.strategy import Strategy
from bot.risk import RiskManager
from bot.telegram_bot import broadcast, poll_updates, handle_update, get_subscriber_count

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

COOLDOWN_SECONDS = 45 * 60
BINANCE_WS_URL = "wss://fstream.binance.com/ws/btcusdt@aggTrade"

@dataclass
class LivePosition:
    side: str
    entry: float
    size: float
    sl: float
    tp: float
    leverage: int
    timestamp: float
    unrealized_pnl: float = 0.0

    def update_pnl(self, price):
        if self.side == "LONG":
            self.unrealized_pnl = (price - self.entry) * self.size
        else:
            self.unrealized_pnl = (self.entry - price) * self.size

    def check_exit(self, price):
        if self.side == "LONG":
            if price <= self.sl: return "SL"
            if price >= self.tp: return "TP"
        else:
            if price >= self.sl: return "SL"
            if price <= self.tp: return "TP"
        return None

    def to_dict(self):
        return asdict(self)

class BotState:
    def __init__(self):
        self.running = False
        self.leverage = 5
        self.symbol = "BTC/USDT"
        self.timeframe = "15m"
        self.current_price = 0.0
        self.last_signal = None
        self.last_update = 0.0
        self.status_message = "Idle"
        self.binance_balance = {"total": 0, "free": 0, "used": 0}

    def to_dict(self):
        return {
            "running": self.running,
            "leverage": self.leverage,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "current_price": self.current_price,
            "last_signal": self.last_signal,
            "last_update": self.last_update,
            "status_message": self.status_message,
            "binance_balance": self.binance_balance,
        }

class TradingBot:
    def __init__(self, api_key="", api_secret="", strategy_params=None, telegram_token=""):
        self.state = BotState()
        self.has_api_keys = bool(api_key and api_secret)
        self.telegram_token = telegram_token
        self.exchange = BinanceFutures(api_key, api_secret)
        self.strategy = Strategy(params=strategy_params or {})
        self.risk = RiskManager(max_leverage=100)
        self.ws_clients = set()
        self._strategy_task = None
        self._price_task = None
        self._tg_task = None
        self._stop_event = asyncio.Event()
        self.live_position: Optional[LivePosition] = None
        self.orphan_detected = False
        self._last_signal_type = "FLAT"
        self._last_trade_close_time = 0.0
        self._tg_last_update_id = 0
        self._realtime_price = 0.0
        self._exit_lock = asyncio.Lock()
        logger.info(f"Kenny v2 initialized. API: {'YES' if self.has_api_keys else 'NO'}")
        self._restore_position()

    def _in_cooldown(self):
        if self._last_trade_close_time == 0:
            return False, 0
        elapsed = time.time() - self._last_trade_close_time
        remaining = COOLDOWN_SECONDS - elapsed
        return (True, int(remaining / 60)) if remaining > 0 else (False, 0)


    async def _tg_broadcast(self, msg):
        if not self.telegram_token:
            return
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, broadcast, self.telegram_token, msg)
        except Exception as e:
            logger.warning(f"Telegram broadcast failed: {e}")

    def start(self):
        if self.state.running:
            return
        self.state.running = True
        self.state.status_message = "Running"
        self._stop_event.clear()
        self._strategy_task = asyncio.create_task(self._strategy_loop())
        self._price_task = asyncio.create_task(self._price_stream_loop())
        if self.telegram_token:
            self._tg_task = asyncio.create_task(self._telegram_poll_loop())
            asyncio.create_task(self._tg_broadcast("⚔️ <b>KENNY is now online</b>\nWatching BTC/USDT for signals..."))
        logger.info("Kenny started")

    def stop(self):
        self.state.running = False
        self.state.status_message = "Stopped"
        self._stop_event.set()
        for task in [self._strategy_task, self._price_task, self._tg_task]:
            if task and not task.done():
                task.cancel()
        self._strategy_task = self._price_task = self._tg_task = None
        asyncio.create_task(self._broadcast())

    def set_leverage(self, leverage):
        self.state.leverage = max(1, min(leverage, 100))

    def update_strategy(self, params):
        self.strategy.update_params(params)
        self._save_config(params)

    def _save_config(self, params):
        try:
            from pathlib import Path
            config_path = Path(__file__).parent.parent / "config.json"
            config = {}
            if config_path.exists():
                with open(config_path) as f:
                    config = json.load(f)
            config["strategy"] = params
            with open(config_path, "w") as f:
                json.dump(config, f, indent=2)
        except Exception as e:
            logger.error(f"Config save failed: {e}")

    async def _price_stream_loop(self):
        logger.info("Starting real-time price stream...")
        while self.state.running:
            try:
                async with websockets.connect(BINANCE_WS_URL, ping_interval=20) as ws:
                    logger.info("Binance price stream connected")
                    async for raw in ws:
                        if not self.state.running:
                            break
                        try:
                            msg = json.loads(raw)
                            price = float(msg.get("p", 0))
                            if price > 0:
                                self._realtime_price = price
                                self.state.current_price = price
                                if self.live_position and not self._exit_lock.locked():
                                    await self._check_exit_realtime(price)
                        except Exception as e:
                            logger.warning(f"Price stream parse error: {e}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"Price stream disconnected: {e}. Reconnecting in 2s...")
                await asyncio.sleep(2)
        logger.info("Price stream stopped")

    async def _check_exit_realtime(self, price: float):
        if not self.live_position:
            return
        exit_reason = self.live_position.check_exit(price)
        if not exit_reason:
            self.live_position.update_pnl(price)
            return
        async with self._exit_lock:
            if not self.live_position:
                return
            if not self.live_position.check_exit(price):
                return
            pos = self.live_position
            try:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, lambda: self.exchange.close_position_market(
                    self.state.symbol, pos.side, pos.size
                ))
                pnl = pos.unrealized_pnl
                self._last_trade_close_time = time.time()
                self.state.status_message = f"Closed {pos.side} — {exit_reason} | PnL: {pnl:+.4f}"
                logger.info(f"[REALTIME EXIT] {pos.side} {exit_reason} @ ${price:,.2f} PnL:{pnl:+.4f}")
                if self.telegram_token:
                    emoji = "✅" if pnl >= 0 else "❌"
                    await self._tg_broadcast(
                        f"{emoji} <b>KENNY CLOSED {pos.side} — {exit_reason}</b>\n"
                        f"Entry: ${pos.entry:,.2f}\nExit: ${price:,.2f}\n"
                        f"PnL: <b>{'+'if pnl>=0 else ''}{pnl:.4f} USDT</b>"
                    )
                self.live_position = None
                self._clear_position()
                await self._broadcast()
            except Exception as e:
                logger.error(f"Realtime exit failed: {e}")
                self.state.status_message = f"⚠ Exit failed — close manually on Binance!"
                if self.telegram_token:
                    await self._tg_broadcast(f"⚠️ <b>EXIT FAILED</b> — close manually!\n{str(e)[:100]}")

    async def _telegram_poll_loop(self):
        while self.state.running:
            try:
                updates, self._tg_last_update_id = poll_updates(self.telegram_token, self._tg_last_update_id)
                for update in updates:
                    handle_update(self.telegram_token, update)
            except Exception as e:
                logger.warning(f"Telegram poll error: {e}")
            await asyncio.sleep(3)

    async def _strategy_loop(self):
        logger.info("Strategy loop started")
        if self.has_api_keys:
            await self._check_orphan()
        while self.state.running:
            try:
                await self._strategy_tick()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Strategy tick error: {e}")
                self.state.status_message = f"Error: {str(e)[:80]}"
                await self._broadcast()
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=120)
                break
            except asyncio.TimeoutError:
                pass
        logger.info("Strategy loop ended")

    async def _check_orphan(self):
        try:
            loop = asyncio.get_event_loop()
            pos = await loop.run_in_executor(None, lambda: self.exchange.get_open_position(self.state.symbol))
            if pos and not self.live_position:
                self.orphan_detected = True
                self.state.status_message = f"⚠ Open {pos['side']} detected — close manually on Binance"
                await self._broadcast()
        except Exception as e:
            logger.error(f"Orphan check failed: {e}")

    async def _strategy_tick(self):
        loop = asyncio.get_event_loop()
        df = await loop.run_in_executor(None, lambda: self.exchange.fetch_ohlcv(self.state.symbol, self.state.timeframe))
        self.state.last_update = time.time()
        price = self._realtime_price if self._realtime_price > 0 else float(df.iloc[-1]["close"])
        self.state.current_price = price

        if self.has_api_keys:
            try:
                bal = await loop.run_in_executor(None, self.exchange.fetch_balance)
                self.state.binance_balance = bal
            except Exception as e:
                logger.warning(f"Balance fetch failed: {e}")

        signal = self.strategy.analyze(df)
        self.state.last_signal = {
            "type": signal.type, "reason": signal.reason,
            "ema21": round(signal.ema21, 2), "ema55": round(signal.ema55, 2),
            "rsi": round(signal.rsi, 2), "atr": round(signal.atr, 2),
            "volume_ratio": round(signal.volume_ratio, 3),
            "pullback": signal.pullback, "choppy": signal.choppy,
            "conditions": {k: bool(v) for k, v in signal.conditions.items()},
        }

        cooling, mins_left = self._in_cooldown()
        if signal.type in ("LONG", "SHORT") and signal.type != self._last_signal_type and not cooling:
            sl, tp = self.strategy.calculate_sl_tp(price, signal.type, signal.atr)
            balance = self.state.binance_balance.get("total", 0)
            risk_usd = balance * (self.strategy.risk_pct / 100) * self.state.leverage
            emoji = "🟢" if signal.type == "LONG" else "🔴"
            direction = "BUY LONG ▲" if signal.type == "LONG" else "SELL SHORT ▼"
            sl_pct = abs(price - sl) / price * 100
            tp_pct = abs(price - tp) / price * 100
            cond_lines = "\n".join(f"  {'✅' if v else '❌'} {k.replace('_',' ').title()}" for k, v in signal.conditions.items())
            msg = (
                f"{emoji} <b>KENNY SIGNAL — {direction}</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"📍 <b>Entry:</b> ${price:,.2f}\n"
                f"🛑 <b>SL:</b> ${sl:,.2f} (-{sl_pct:.2f}%)\n"
                f"🎯 <b>TP:</b> ${tp:,.2f} (+{tp_pct:.2f}%)\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"⚡ <b>Leverage:</b> {self.state.leverage}x | <b>Risk:</b> ${risk_usd:.2f}\n"
                f"📊 ATR: {signal.atr:.0f} | RSI: {signal.rsi:.1f} | Vol: {signal.volume_ratio:.2f}x\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"{cond_lines}\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"⚠️ DYOR. Not financial advice."
            )
            if self.telegram_token:
                await self._tg_broadcast(msg)

        self._last_signal_type = signal.type

        if self.orphan_detected:
            pos = await loop.run_in_executor(None, lambda: self.exchange.get_open_position(self.state.symbol))
            if not pos:
                self.orphan_detected = False
                self.state.status_message = "Orphan cleared — resuming"
            else:
                self.state.status_message = f"⚠ Open {pos['side']} on Binance — close manually"
            await self._broadcast()
            return

        if self.live_position:
            # REST fallback — check exit using strategy tick price (every 120s)
            # in case price stream is down
            exit_reason = self.live_position.check_exit(price)
            if exit_reason and not self._exit_lock.locked():
                logger.warning(f"REST fallback exit triggered: {exit_reason} @ {price}")
                await self._check_exit_realtime(price)
            else:
                self.live_position.update_pnl(price)
            await self._broadcast()
            return

        cooling, mins_left = self._in_cooldown()
        if cooling:
            self.state.status_message = f"⏳ Cooldown — {mins_left} min remaining"
            await self._broadcast()
            return

        if signal.type not in ("LONG", "SHORT"):
            await self._broadcast()
            return

        # Fresh balance fetch right before opening position
        try:
            fresh_bal = await loop.run_in_executor(None, self.exchange.fetch_balance)
            if fresh_bal.get("total", 0) > 0:
                self.state.binance_balance = fresh_bal
        except Exception as e:
            logger.warning(f"Fresh balance fetch failed: {e}")
        balance = self.state.binance_balance.get("total", 0)
        if balance <= 0:
            self.state.status_message = "No balance available"
            await self._broadcast()
            return

        sl, tp = self.strategy.calculate_sl_tp(price, signal.type, signal.atr)
        size = self.risk.calculate_position_size(balance, price, sl, self.state.leverage, self.strategy.risk_pct)

        if not self.risk.validate_trade(balance, size, price, self.state.leverage):
            self.state.status_message = f"Signal {signal.type} — insufficient balance (${balance:.2f})"
            await self._broadcast()
            return

        entry_side = "buy" if signal.type == "LONG" else "sell"
        try:
            await loop.run_in_executor(None, lambda: self.exchange.set_leverage(self.state.symbol, self.state.leverage))
            order = await loop.run_in_executor(None, lambda: self.exchange.place_market_order(self.state.symbol, entry_side, size))
            fill_price = float(order.get("average") or price)
            sl, tp = self.strategy.calculate_sl_tp(fill_price, signal.type, signal.atr)
            self.live_position = LivePosition(
                side=signal.type, entry=fill_price, size=size,
                sl=sl, tp=tp, leverage=self.state.leverage, timestamp=time.time()
            )
            self._save_position()
            self.state.status_message = f"Opened {signal.type} @ ${fill_price:,.2f} | SL: ${sl:,.2f} | TP: ${tp:,.2f}"
            logger.info(f"Opened {signal.type} @ ${fill_price} SL:${sl} TP:${tp}")
            if self.telegram_token:
                await self._tg_broadcast(
                    f"{'🟢' if signal.type=='LONG' else '🔴'} <b>KENNY OPENED {signal.type}</b>\n"
                    f"Entry: ${fill_price:,.2f}\nSL: ${sl:,.2f}\nTP: ${tp:,.2f}\nSize: {size} BTC"
                )
        except Exception as e:
            logger.error(f"Open position failed: {e}")
            self.state.status_message = f"Order failed: {str(e)[:60]}"

        await self._broadcast()

    async def _broadcast(self):
        if not self.ws_clients:
            return
        msg = json.dumps(self._build_payload())
        for ws in list(self.ws_clients):
            try:
                await ws.send_text(msg)
            except Exception:
                self.ws_clients.discard(ws)

    def _build_payload(self):
        cooling, mins_left = self._in_cooldown()
        return {
            "type": "update",
            "state": self.state.to_dict(),
            "position": self.live_position.to_dict() if self.live_position else None,
            "strategy_params": self.strategy.get_params(),
            "cooldown": {"active": cooling, "minutes_remaining": mins_left},
            "subscriber_count": get_subscriber_count(),
        }


    def _save_position(self):
        import json
        from pathlib import Path
        try:
            pos_file = Path(__file__).parent.parent / "live_position.json"
            with open(pos_file, "w") as f:
                json.dump(self.live_position.to_dict(), f)
            logger.info("Position saved to disk")
        except Exception as e:
            logger.warning(f"Failed to save position: {e}")

    def _clear_position(self):
        from pathlib import Path
        try:
            pos_file = Path(__file__).parent.parent / "live_position.json"
            if pos_file.exists():
                pos_file.unlink()
                logger.info("Position file cleared")
        except Exception as e:
            logger.warning(f"Failed to clear position: {e}")

    def _restore_position(self):
        import json
        from pathlib import Path
        try:
            pos_file = Path(__file__).parent.parent / "live_position.json"
            if pos_file.exists():
                with open(pos_file) as f:
                    data = json.load(f)
                self.live_position = LivePosition(**data)
                logger.warning(f"Restored position from disk: {data['side']} @ ${data['entry']} SL:${data['sl']} TP:${data['tp']}")
        except Exception as e:
            logger.warning(f"Failed to restore position: {e}")
    def get_snapshot(self):
        return self._build_payload()
