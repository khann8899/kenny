import ccxt
import pandas as pd
from typing import Optional
import logging
logger = logging.getLogger(__name__)

class BinanceFutures:
    def __init__(self, api_key="", api_secret=""):
        self.exchange = ccxt.binance({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
            'options': {'defaultType': 'future'}
        })

    def fetch_ohlcv(self, symbol="BTC/USDT", timeframe="15m", limit=200):
        try:
            raw = self.exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
            df = pd.DataFrame(raw, columns=["timestamp","open","high","low","close","volume"])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
            return df.set_index("timestamp")
        except Exception as e:
            logger.error(f"OHLCV fetch failed: {e}")
            raise

    def fetch_ticker(self, symbol="BTC/USDT"):
        try:
            return self.exchange.fetch_ticker(symbol)
        except Exception as e:
            logger.error(f"Ticker fetch failed: {e}")
            raise

    def fetch_balance(self):
        try:
            bal = self.exchange.fetch_balance({'type': 'future'})
            return {
                "total": float(bal.get("total", {}).get("USDT", 0) or 0),
                "free": float(bal.get("free", {}).get("USDT", 0) or 0),
                "used": float(bal.get("used", {}).get("USDT", 0) or 0),
            }
        except Exception as e:
            logger.error(f"Balance fetch failed: {e}")
            return {"total": 0, "free": 0, "used": 0}

    def place_market_order(self, symbol, side, amount):
        try:
            logger.info(f"[LIVE] Market {side.upper()} {amount:.3f} {symbol}")
            order = self.exchange.create_market_order(symbol, side, amount)
            logger.info(f"[LIVE] Filled: {order.get('id')} @ {order.get('average')}")
            return order
        except Exception as e:
            logger.error(f"Market order failed: {e}")
            raise

    def close_position_market(self, symbol, side, amount):
        close_side = "sell" if side == "LONG" else "buy"
        try:
            order = self.exchange.create_market_order(symbol, close_side, amount, params={"reduceOnly": True})
            logger.info(f"[LIVE] Position closed: {order.get('id')}")
            return order
        except Exception as e:
            logger.error(f"Close position failed: {e}")
            raise

    def get_open_position(self, symbol):
        try:
            positions = self.exchange.fetch_positions([symbol])
            for pos in positions:
                contracts = float(pos.get("contracts", 0) or 0)
                if contracts != 0:
                    return {
                        "side": "LONG" if contracts > 0 else "SHORT",
                        "size": abs(contracts),
                        "entry": float(pos.get("entryPrice", 0) or 0),
                        "unrealized_pnl": float(pos.get("unrealizedPnl", 0) or 0),
                    }
            return None
        except Exception as e:
            logger.error(f"Position fetch failed: {e}")
            return None

    def set_leverage(self, symbol, leverage):
        try:
            self.exchange.set_leverage(leverage, symbol)
            logger.info(f"Leverage set to {leverage}x")
        except Exception as e:
            logger.error(f"Set leverage failed: {e}")
