from __future__ import annotations

import threading
import time
from typing import Any

from .agent import TradingAgent
from .config import TradingConfig
from .market_data import MarketDataFeed
from .models import Bar


class LiveTradingSession:
    def __init__(
        self,
        config: TradingConfig,
        bars: list[Bar],
        step_seconds: float = 0.75,
        market_feed: MarketDataFeed | None = None,
    ) -> None:
        self.config = config
        self.bars = bars
        self.step_seconds = step_seconds
        self.market_feed = market_feed
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._boot()

    def _boot(self) -> None:
        if self.market_feed:
            self.bars = self.market_feed.bootstrap_bars()
        self.agent = TradingAgent(self.config)
        self.frame_index = 0
        self.playing = True
        self.completed = False
        self.latest_timestamp: str | None = None
        self.fills_seen = 0
        self.trades_seen = 0
        self.fill_history: list[dict[str, Any]] = []
        self.trade_history: list[dict[str, Any]] = []
        self.equity_history: list[dict[str, Any]] = []
        self.last_signals: list[dict[str, Any]] = []
        self.last_positions: list[dict[str, Any]] = []
        self.last_bar: dict[str, Any] | None = None
        self.last_portfolio: dict[str, Any] = {
            "equity": round(self.config.initial_capital, 2),
            "cash": round(self.config.initial_capital, 2),
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "drawdown_pct": 0.0,
            "peak_equity": round(self.config.initial_capital, 2),
            "positions": [],
        }
        if self.market_feed and self.bars:
            self._fast_forward_existing_bars()

    def _capture_new_activity(self) -> None:
        new_fills = self.agent.broker.fills[self.fills_seen :]
        new_trades = self.agent.broker.trades[self.trades_seen :]
        self.fills_seen = len(self.agent.broker.fills)
        self.trades_seen = len(self.agent.broker.trades)
        self.fill_history.extend(self._serialize_fill(fill) for fill in new_fills)
        self.trade_history.extend(self._serialize_trade(trade) for trade in new_trades)
        self.fill_history = self.fill_history[-400:]
        self.trade_history = self.trade_history[-400:]

    def _fast_forward_existing_bars(self) -> None:
        for index, bar in enumerate(self.bars):
            self.agent.on_bar(bar)
            self.frame_index = index + 1
            self.latest_timestamp = bar.timestamp.isoformat()
            self.last_bar = {
                "symbol": bar.symbol,
                "timestamp": self.latest_timestamp,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
            }
            self._capture_new_activity()
            self._refresh_state()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        self.stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            should_step = False
            with self.lock:
                if self.playing and not self.completed and self.frame_index >= len(self.bars) and self.market_feed:
                    self.bars.extend(self.market_feed.poll_new_bars())
                should_step = self.playing and not self.completed and self.frame_index < len(self.bars)
            if should_step:
                self.step_once()
            time.sleep(self.step_seconds)

    def _serialize_fill(self, fill) -> dict[str, Any]:
        return {
            "timestamp": fill.timestamp.isoformat(),
            "symbol": fill.symbol,
            "side": fill.side,
            "quantity": fill.quantity,
            "price": round(fill.price, 2),
            "fees": round(fill.fees, 2),
            "reason": fill.reason,
        }

    def _serialize_trade(self, trade) -> dict[str, Any]:
        return {
            "symbol": trade.symbol,
            "side": trade.side,
            "entry_time": trade.entry_time.isoformat(),
            "exit_time": trade.exit_time.isoformat(),
            "quantity": trade.quantity,
            "entry_price": round(trade.entry_price, 2),
            "exit_price": round(trade.exit_price, 2),
            "gross_pnl": round(trade.gross_pnl, 2),
            "net_pnl": round(trade.net_pnl, 2),
            "fees": round(trade.fees, 2),
            "exit_reason": trade.exit_reason,
        }

    def _serialize_signal(self, signal) -> dict[str, Any]:
        return {
            "symbol": signal.symbol,
            "timestamp": signal.timestamp.isoformat(),
            "momentum": round(signal.momentum, 4),
            "mean_reversion": round(signal.mean_reversion, 4),
            "rsi_confirmation": round(signal.rsi_confirmation, 4),
            "bollinger_percent_b": round(signal.bollinger_percent_b, 4),
            "regime_multiplier": round(signal.regime_multiplier, 2),
            "composite": round(signal.composite, 4),
            "confidence": round(signal.confidence, 4),
            "direction": signal.direction,
        }

    def _refresh_state(self) -> None:
        state = self.agent.broker.mark_to_market(self.agent.latest_marks)
        positions = []
        for symbol, position in sorted(state.positions.items()):
            mark = self.agent.latest_marks.get(symbol, position.entry_price)
            positions.append(
                {
                    "symbol": symbol,
                    "side": position.side,
                    "quantity": position.quantity,
                    "entry_price": round(position.entry_price, 2),
                    "mark_price": round(mark, 2),
                    "unrealized_pnl": round(position.unrealized_pnl(mark), 2),
                    "entry_time": position.entry_time.isoformat(),
                    "confidence": round(position.signal_confidence, 4),
                }
            )
        self.last_positions = positions
        self.last_portfolio = {
            "equity": round(state.equity, 2),
            "cash": round(state.cash, 2),
            "realized_pnl": round(state.realized_pnl, 2),
            "unrealized_pnl": round(state.unrealized_pnl, 2),
            "drawdown_pct": round(state.drawdown * 100, 2),
            "peak_equity": round(state.peak_equity, 2),
            "positions": positions,
        }
        if self.latest_timestamp:
            self.equity_history.append(
                {
                    "timestamp": self.latest_timestamp,
                    "equity": self.last_portfolio["equity"],
                }
            )
            self.equity_history = self.equity_history[-240:]
        self.last_signals = [
            self._serialize_signal(signal)
            for signal in sorted(self.agent.latest_signals.values(), key=lambda item: item.symbol)
        ]

    def step_once(self) -> None:
        with self.lock:
            if self.frame_index >= len(self.bars) and self.market_feed:
                self.bars.extend(self.market_feed.poll_new_bars())
            if self.completed or self.frame_index >= len(self.bars):
                if not self.market_feed:
                    self.completed = True
                    self.playing = False
                return

            bar = self.bars[self.frame_index]
            self.agent.on_bar(bar)
            self.frame_index += 1
            self.latest_timestamp = bar.timestamp.isoformat()
            self.last_bar = {
                "symbol": bar.symbol,
                "timestamp": self.latest_timestamp,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
            }

            self._capture_new_activity()
            self._refresh_state()

            if self.frame_index >= len(self.bars) and not self.market_feed:
                if self.config.force_flat_at_close and self.agent.broker.positions:
                    self.agent._close_all_positions(bar, "final_flatten")
                    extra_fills = self.agent.broker.fills[self.fills_seen :]
                    extra_trades = self.agent.broker.trades[self.trades_seen :]
                    self.fills_seen = len(self.agent.broker.fills)
                    self.trades_seen = len(self.agent.broker.trades)
                    self.fill_history.extend(self._serialize_fill(fill) for fill in extra_fills)
                    self.trade_history.extend(self._serialize_trade(trade) for trade in extra_trades)
                    self._refresh_state()
                self.completed = True
                self.playing = False

    def toggle_play(self) -> bool:
        with self.lock:
            if not self.completed:
                self.playing = not self.playing
            return self.playing

    def pause(self) -> None:
        with self.lock:
            self.playing = False

    def resume(self) -> None:
        with self.lock:
            if not self.completed:
                self.playing = True

    def reset(self) -> None:
        with self.lock:
            self._boot()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            wins = sum(1 for trade in self.trade_history if trade["net_pnl"] > 0)
            trade_count = len(self.trade_history)
            win_rate = round((wins / trade_count) * 100, 2) if trade_count else 0.0
            return {
                "config": {
                    "initial_capital": self.config.initial_capital,
                    "symbols": self.config.symbols,
                    "min_signal_confidence": self.config.min_signal_confidence,
                    "max_position_pct": self.config.max_position_pct,
                    "stop_loss_pct": self.config.stop_loss_pct,
                    "take_profit_pct": self.config.take_profit_pct,
                    "daily_loss_limit_pct": self.config.daily_loss_limit_pct,
                    "portfolio_drawdown_limit_pct": self.config.portfolio_drawdown_limit_pct,
                },
                "runtime": {
                    "frame_index": self.frame_index,
                    "total_frames": len(self.bars),
                    "playing": self.playing,
                    "completed": self.completed,
                    "timestamp": self.latest_timestamp,
                },
                "portfolio": self.last_portfolio,
                "signals": self.last_signals,
                "fills": self.fill_history[-60:],
                "trades": self.trade_history[-60:],
                "equity_history": self.equity_history[-180:],
                "bar": self.last_bar,
                "summary": {
                    "closed_trades": trade_count,
                    "fills_count": len(self.fill_history),
                    "win_rate_pct": win_rate,
                    "metrics": dict(self.agent.metrics),
                    "halt_events": list(self.agent.halt_events),
                },
            }
