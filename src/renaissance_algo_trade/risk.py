from __future__ import annotations

from dataclasses import dataclass

from .config import TradingConfig
from .models import Position, SignalSnapshot


@dataclass(slots=True)
class RiskDecision:
    allowed: bool
    quantity: int = 0
    reason: str = ""


class RiskManager:
    def __init__(self, config: TradingConfig) -> None:
        self.config = config
        self.day_start_equity: float | None = None
        self.halt_reason: str | None = None

    def start_day(self, equity: float) -> None:
        self.day_start_equity = equity
        self.halt_reason = None

    def daily_loss_exceeded(self, equity: float) -> bool:
        if self.day_start_equity is None:
            self.day_start_equity = equity
        return equity <= self.day_start_equity * (1.0 - self.config.daily_loss_limit_pct)

    def drawdown_exceeded(self, peak_equity: float, equity: float) -> bool:
        return equity <= peak_equity * (1.0 - self.config.portfolio_drawdown_limit_pct)

    def check_halt(self, equity: float, peak_equity: float) -> str | None:
        if self.daily_loss_exceeded(equity):
            self.halt_reason = "Daily loss circuit breaker triggered"
        elif self.drawdown_exceeded(peak_equity, equity):
            self.halt_reason = "Portfolio drawdown limit triggered"
        return self.halt_reason

    def position_size(
        self,
        signal: SignalSnapshot,
        price: float,
        available_equity: float,
        current_gross_exposure: float,
    ) -> RiskDecision:
        if self.halt_reason:
            return RiskDecision(False, reason=self.halt_reason)
        if signal.confidence < self.config.min_signal_confidence:
            return RiskDecision(False, reason="Signal confidence below threshold")
        if price <= 0:
            return RiskDecision(False, reason="Invalid price")

        max_position_value = available_equity * self.config.max_position_pct
        confidence_edge = max(signal.confidence - self.config.min_signal_confidence, 0.0)
        kelly_scalar = min(1.0, confidence_edge / (1.0 - self.config.min_signal_confidence))
        target_value = max_position_value * self.config.fractional_kelly * (0.5 + kelly_scalar)

        remaining_exposure = max(
            0.0,
            (available_equity * self.config.max_gross_exposure_pct) - current_gross_exposure,
        )
        target_value = min(target_value, remaining_exposure, max_position_value)
        quantity = int(target_value // price)

        if quantity < 1:
            return RiskDecision(False, reason="Risk budget too small for one share")
        return RiskDecision(True, quantity=quantity, reason="Approved")

    def stop_take_levels(self, side: str, entry_price: float) -> tuple[float, float]:
        if side == "LONG":
            stop = entry_price * (1.0 - self.config.stop_loss_pct)
            take = entry_price * (1.0 + self.config.take_profit_pct)
        else:
            stop = entry_price * (1.0 + self.config.stop_loss_pct)
            take = entry_price * (1.0 - self.config.take_profit_pct)
        return stop, take

    def exit_reason(self, position: Position, bar_low: float, bar_high: float) -> str | None:
        if position.side == "LONG":
            if bar_low <= position.stop_loss:
                return "stop_loss"
            if bar_high >= position.take_profit:
                return "take_profit"
        else:
            if bar_high >= position.stop_loss:
                return "stop_loss"
            if bar_low <= position.take_profit:
                return "take_profit"
        return None

