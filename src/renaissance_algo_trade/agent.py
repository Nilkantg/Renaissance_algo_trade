from __future__ import annotations

from collections import defaultdict
from datetime import date

from .config import TradingConfig
from .models import Bar, SignalSnapshot
from .paper_broker import PaperBroker
from .risk import RiskManager
from .signals import SignalEngine


class TradingAgent:
    def __init__(self, config: TradingConfig) -> None:
        self.config = config
        self.signal_engine = SignalEngine(config)
        self.risk = RiskManager(config)
        self.broker = PaperBroker(config)
        self.latest_marks: dict[str, float] = {}
        self.latest_signals: dict[str, SignalSnapshot] = {}
        self.current_session: date | None = None
        self.halt_events: list[str] = []
        self.metrics = defaultdict(int)

    def _is_new_session(self, bar: Bar) -> bool:
        return self.current_session != bar.timestamp.date()

    def _start_session(self, bar: Bar) -> None:
        self.current_session = bar.timestamp.date()
        state = self.broker.mark_to_market(self.latest_marks)
        self.risk.start_day(state.equity)

    def _close_all_positions(self, bar: Bar, reason: str) -> None:
        for symbol in list(self.broker.positions):
            self.broker.close_position(
                timestamp=bar.timestamp,
                symbol=symbol,
                raw_price=self.latest_marks.get(symbol, self.broker.positions[symbol].entry_price),
                reason=reason,
            )

    def on_bar(self, bar: Bar) -> None:
        if self._is_new_session(bar):
            if self.current_session is not None and self.config.force_flat_at_close:
                self._close_all_positions(bar, "end_of_day")
            self._start_session(bar)

        self.latest_marks[bar.symbol] = bar.close
        signal = self.signal_engine.update(bar)
        self.latest_signals[bar.symbol] = signal

        position = self.broker.positions.get(bar.symbol)
        if position:
            exit_reason = self.risk.exit_reason(position, bar.low, bar.high)
            if exit_reason:
                exit_price = position.stop_loss if exit_reason == "stop_loss" else position.take_profit
                self.broker.close_position(bar.timestamp, bar.symbol, exit_price, exit_reason)
                self.metrics[f"exit_{exit_reason}"] += 1
                return

            if signal.direction and (
                (position.side == "LONG" and signal.direction < 0)
                or (position.side == "SHORT" and signal.direction > 0)
            ) and signal.confidence >= self.config.min_signal_confidence:
                self.broker.close_position(bar.timestamp, bar.symbol, bar.close, "signal_flip")
                self.metrics["exit_signal_flip"] += 1
                position = None

        state = self.broker.mark_to_market(self.latest_marks)
        halt_reason = self.risk.check_halt(state.equity, state.peak_equity)
        if halt_reason:
            if not self.halt_events or self.halt_events[-1] != halt_reason:
                self.halt_events.append(f"{bar.timestamp.isoformat()} {halt_reason}")
            if self.broker.positions:
                self._close_all_positions(bar, "risk_halt")
            return

        if position or signal.direction == 0:
            return

        decision = self.risk.position_size(
            signal=signal,
            price=bar.close,
            available_equity=state.equity,
            current_gross_exposure=self.broker.current_gross_exposure(self.latest_marks),
        )
        if not decision.allowed:
            self.metrics[f"blocked_{decision.reason}"] += 1
            return

        side = "LONG" if signal.direction > 0 else "SHORT"
        stop_loss, take_profit = self.risk.stop_take_levels(side, bar.close)
        self.broker.open_position(
            timestamp=bar.timestamp,
            symbol=bar.symbol,
            side=side,
            quantity=decision.quantity,
            raw_price=bar.close,
            stop_loss=stop_loss,
            take_profit=take_profit,
            confidence=signal.confidence,
            reason="entry_signal",
        )
        self.metrics["entries"] += 1

    def run(self, bars: list[Bar]) -> dict[str, object]:
        for bar in bars:
            self.on_bar(bar)
        if bars and self.config.force_flat_at_close and self.broker.positions:
            self._close_all_positions(bars[-1], "final_flatten")

        final_state = self.broker.mark_to_market(self.latest_marks)
        win_rate = 0.0
        if self.broker.trades:
            wins = sum(1 for trade in self.broker.trades if trade.net_pnl > 0)
            win_rate = wins / len(self.broker.trades)

        return {
            "final_equity": round(final_state.equity, 2),
            "cash": round(final_state.cash, 2),
            "realized_pnl": round(final_state.realized_pnl, 2),
            "unrealized_pnl": round(final_state.unrealized_pnl, 2),
            "max_drawdown_pct": round(final_state.drawdown * 100, 2),
            "trade_count": len(self.broker.trades),
            "win_rate_pct": round(win_rate * 100, 2),
            "open_positions": len(final_state.positions),
            "halt_events": list(self.halt_events),
            "metrics": dict(self.metrics),
            "trades": self.broker.trades,
            "fills": self.broker.fills,
        }

