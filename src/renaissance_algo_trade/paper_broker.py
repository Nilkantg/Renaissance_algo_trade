from __future__ import annotations

from dataclasses import dataclass, field

from .config import TradingConfig
from .models import Fill, PortfolioState, Position, Side, TradeRecord


@dataclass(slots=True)
class PaperBroker:
    config: TradingConfig
    cash: float = field(init=False)
    realized_pnl: float = field(default=0.0, init=False)
    peak_equity: float = field(init=False)
    positions: dict[str, Position] = field(default_factory=dict, init=False)
    trades: list[TradeRecord] = field(default_factory=list, init=False)
    fills: list[Fill] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        self.cash = self.config.initial_capital
        self.peak_equity = self.config.initial_capital

    def fee_for_notional(self, notional: float) -> float:
        return abs(notional) * (self.config.fee_bps / 10_000)

    def apply_slippage(self, side: str, price: float) -> float:
        slip = self.config.slippage_bps / 10_000
        if side == "BUY":
            return price * (1.0 + slip)
        return price * (1.0 - slip)

    def current_gross_exposure(self, marks: dict[str, float]) -> float:
        total = 0.0
        for symbol, position in self.positions.items():
            total += abs(position.quantity * marks.get(symbol, position.entry_price))
        return total

    def mark_to_market(self, marks: dict[str, float]) -> PortfolioState:
        unrealized = 0.0
        inventory_value = 0.0
        for symbol, position in self.positions.items():
            mark_price = marks.get(symbol, position.entry_price)
            unrealized += position.unrealized_pnl(mark_price)
            if position.side == "LONG":
                inventory_value += position.quantity * mark_price
            else:
                inventory_value -= position.quantity * mark_price
        equity = self.cash + inventory_value
        self.peak_equity = max(self.peak_equity, equity)
        drawdown = 0.0 if self.peak_equity == 0 else 1.0 - (equity / self.peak_equity)
        return PortfolioState(
            cash=self.cash,
            equity=equity,
            realized_pnl=self.realized_pnl,
            unrealized_pnl=unrealized,
            drawdown=drawdown,
            peak_equity=self.peak_equity,
            positions=dict(self.positions),
        )

    def open_position(
        self,
        timestamp,
        symbol: str,
        side: Side,
        quantity: int,
        raw_price: float,
        stop_loss: float,
        take_profit: float,
        confidence: float,
        reason: str,
    ) -> None:
        order_side = "BUY" if side == "LONG" else "SELL"
        price = self.apply_slippage(order_side, raw_price)
        notional = price * quantity
        fees = self.fee_for_notional(notional)

        if side == "LONG":
            self.cash -= notional + fees
        else:
            self.cash += notional - fees

        self.positions[symbol] = Position(
            symbol=symbol,
            side=side,
            quantity=quantity,
            entry_price=price,
            entry_time=timestamp,
            stop_loss=stop_loss,
            take_profit=take_profit,
            signal_confidence=confidence,
        )
        self.fills.append(Fill(timestamp, symbol, order_side, quantity, price, fees, reason))

    def close_position(self, timestamp, symbol: str, raw_price: float, reason: str) -> None:
        position = self.positions.pop(symbol)
        order_side = "SELL" if position.side == "LONG" else "BUY"
        price = self.apply_slippage(order_side, raw_price)
        notional = price * position.quantity
        fees = self.fee_for_notional(notional)

        if position.side == "LONG":
            self.cash += notional - fees
            gross_pnl = (price - position.entry_price) * position.quantity
        else:
            self.cash -= notional + fees
            gross_pnl = (position.entry_price - price) * position.quantity

        entry_notional = position.entry_price * position.quantity
        entry_fees = self.fee_for_notional(entry_notional)
        net_pnl = gross_pnl - entry_fees - fees
        self.realized_pnl += net_pnl
        self.fills.append(Fill(timestamp, symbol, order_side, position.quantity, price, fees, reason))
        self.trades.append(
            TradeRecord(
                symbol=symbol,
                side=position.side,
                entry_time=position.entry_time,
                exit_time=timestamp,
                quantity=position.quantity,
                entry_price=position.entry_price,
                exit_price=price,
                gross_pnl=gross_pnl,
                net_pnl=net_pnl,
                fees=entry_fees + fees,
                exit_reason=reason,
            )
        )
