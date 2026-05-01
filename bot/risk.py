import logging
logger = logging.getLogger(__name__)

BINANCE_MIN_NOTIONAL = 140.0
BINANCE_MIN_BTC = 0.001
BINANCE_BTC_PRECISION = 3

class RiskManager:
    def __init__(self, max_leverage=100):
        self.max_leverage = max_leverage

    def calculate_position_size(self, balance, entry, stop_loss, leverage, risk_pct):
        """New formula: position notional = balance * risk_pct/100 * leverage"""
        leverage = min(leverage, self.max_leverage)
        target_notional = balance * (risk_pct / 100) * leverage
        # Cap to 95% of balance as margin
        max_notional = balance * 0.95 * leverage
        notional = min(target_notional, max_notional)
        position_size = notional / entry

        # Enforce minimum
        min_size = BINANCE_MIN_NOTIONAL / entry
        if position_size < min_size:
            required_margin = BINANCE_MIN_NOTIONAL / leverage
            if required_margin <= balance * 0.95:
                position_size = min_size
            else:
                logger.debug(f"Cannot afford minimum notional. Need ${required_margin:.2f}, have ${balance:.2f}")
                return 0.0

        position_size = max(position_size, BINANCE_MIN_BTC)
        position_size = round(position_size, BINANCE_BTC_PRECISION)
        notional = position_size * entry
        margin = notional / leverage
        logger.info(f"Position: {position_size} BTC | Notional: ${notional:.2f} | Margin: ${margin:.2f}")
        return position_size

    def validate_trade(self, balance, position_size, entry, leverage):
        if position_size <= 0:
            return False
        if position_size < BINANCE_MIN_BTC:
            logger.debug(f"Below min BTC: {position_size}")
            return False
        notional = position_size * entry
        margin = notional / leverage
        if margin > balance * 0.95:
            logger.debug(f"Margin ${margin:.2f} > 95% of balance ${balance:.2f}")
            return False
        if notional < BINANCE_MIN_NOTIONAL:
            logger.debug(f"Notional ${notional:.2f} below minimum")
            return False
        return True
