from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time


@dataclass(slots=True)
class TradingConfig:
    initial_capital: float = 1_000_000.0
    symbols: list[str] = field(
        default_factory=lambda: ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK"]
    )
    market_open: time = time(hour=9, minute=15)
    market_close: time = time(hour=15, minute=30)
    bar_interval_minutes: int = 5

    momentum_periods: tuple[int, int, int] = (5, 10, 20)
    mean_reversion_window: int = 20
    rsi_period: int = 14
    bollinger_window: int = 20
    bollinger_std_dev: float = 2.0

    min_signal_confidence: float = 0.55
    regime_boost: float = 1.2
    regime_dampen: float = 0.6

    max_position_pct: float = 0.08
    fractional_kelly: float = 0.25
    stop_loss_pct: float = 0.03
    take_profit_pct: float = 0.06
    daily_loss_limit_pct: float = 0.02
    portfolio_drawdown_limit_pct: float = 0.10

    fee_bps: float = 4.0
    slippage_bps: float = 1.5
    max_gross_exposure_pct: float = 0.75
    force_flat_at_close: bool = True

