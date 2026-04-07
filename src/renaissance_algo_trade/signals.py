from __future__ import annotations

from .config import TradingConfig
from .indicators import (
    bollinger_percent_b_signal,
    momentum_signal,
    rsi_confirmation_signal,
    zscore_mean_reversion,
)
from .models import Bar, SignalSnapshot


class SignalEngine:
    def __init__(self, config: TradingConfig) -> None:
        self.config = config
        self.history: dict[str, list[float]] = {}

    def update(self, bar: Bar) -> SignalSnapshot:
        closes = self.history.setdefault(bar.symbol, [])
        closes.append(bar.close)

        momentum = momentum_signal(closes, self.config.momentum_periods)
        mean_reversion = zscore_mean_reversion(closes, self.config.mean_reversion_window)
        rsi_confirmation = rsi_confirmation_signal(closes, self.config.rsi_period)
        bollinger_signal, percent_b = bollinger_percent_b_signal(
            closes, self.config.bollinger_window, self.config.bollinger_std_dev
        )

        raw_score = (
            (0.35 * momentum)
            + (0.30 * mean_reversion)
            + (0.20 * rsi_confirmation)
            + (0.15 * bollinger_signal)
        )

        if momentum == 0.0 or mean_reversion == 0.0:
            regime_multiplier = 1.0
        elif momentum * mean_reversion > 0:
            regime_multiplier = self.config.regime_boost
        else:
            regime_multiplier = self.config.regime_dampen

        composite = max(-1.0, min(1.0, raw_score * 2.4 * regime_multiplier))
        confidence = abs(composite)
        direction = 1 if composite > 0 else -1 if composite < 0 else 0

        return SignalSnapshot(
            symbol=bar.symbol,
            timestamp=bar.timestamp,
            momentum=momentum,
            mean_reversion=mean_reversion,
            rsi_confirmation=rsi_confirmation,
            bollinger_percent_b=percent_b,
            regime_multiplier=regime_multiplier,
            composite=composite,
            confidence=confidence,
            direction=direction,
        )
