from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


Side = Literal["LONG", "SHORT"]


@dataclass(slots=True)
class Bar:
    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(slots=True)
class SignalSnapshot:
    symbol: str
    timestamp: datetime
    momentum: float
    mean_reversion: float
    rsi_confirmation: float
    bollinger_percent_b: float
    regime_multiplier: float
    composite: float
    confidence: float
    direction: int


@dataclass(slots=True)
class Position:
    symbol: str
    side: Side
    quantity: int
    entry_price: float
    entry_time: datetime
    stop_loss: float
    take_profit: float
    signal_confidence: float

    def unrealized_pnl(self, mark_price: float) -> float:
        if self.side == "LONG":
            return (mark_price - self.entry_price) * self.quantity
        return (self.entry_price - mark_price) * self.quantity


@dataclass(slots=True)
class Fill:
    timestamp: datetime
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: int
    price: float
    fees: float
    reason: str


@dataclass(slots=True)
class TradeRecord:
    symbol: str
    side: Side
    entry_time: datetime
    exit_time: datetime
    quantity: int
    entry_price: float
    exit_price: float
    gross_pnl: float
    net_pnl: float
    fees: float
    exit_reason: str


@dataclass(slots=True)
class PortfolioState:
    cash: float
    equity: float
    realized_pnl: float
    unrealized_pnl: float
    drawdown: float
    peak_equity: float
    positions: dict[str, Position] = field(default_factory=dict)

