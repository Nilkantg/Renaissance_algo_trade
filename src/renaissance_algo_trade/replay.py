from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .agent import TradingAgent
from .config import TradingConfig
from .models import Bar


def _round_money(value: float) -> float:
    return round(value, 2)


def _signal_payload(signal) -> dict[str, Any]:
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


def build_replay_payload(config: TradingConfig, bars: list[Bar]) -> dict[str, Any]:
    agent = TradingAgent(config)
    frames: list[dict[str, Any]] = []

    previous_fill_count = 0
    previous_trade_count = 0

    for bar in bars:
        agent.on_bar(bar)
        state = agent.broker.mark_to_market(agent.latest_marks)

        new_fills = agent.broker.fills[previous_fill_count:]
        new_trades = agent.broker.trades[previous_trade_count:]
        previous_fill_count = len(agent.broker.fills)
        previous_trade_count = len(agent.broker.trades)

        positions = []
        for symbol, position in sorted(state.positions.items()):
            mark_price = agent.latest_marks.get(symbol, position.entry_price)
            positions.append(
                {
                    "symbol": symbol,
                    "side": position.side,
                    "quantity": position.quantity,
                    "entry_price": _round_money(position.entry_price),
                    "mark_price": _round_money(mark_price),
                    "unrealized_pnl": _round_money(position.unrealized_pnl(mark_price)),
                    "entry_time": position.entry_time.isoformat(),
                    "confidence": round(position.signal_confidence, 4),
                }
            )

        frame = {
            "timestamp": bar.timestamp.isoformat(),
            "bar": {
                "symbol": bar.symbol,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
            },
            "portfolio": {
                "equity": _round_money(state.equity),
                "cash": _round_money(state.cash),
                "realized_pnl": _round_money(state.realized_pnl),
                "unrealized_pnl": _round_money(state.unrealized_pnl),
                "drawdown_pct": round(state.drawdown * 100, 2),
                "peak_equity": _round_money(state.peak_equity),
                "positions": positions,
            },
            "signals": [_signal_payload(signal) for signal in sorted(agent.latest_signals.values(), key=lambda item: item.symbol)],
            "fills": [
                {
                    "timestamp": fill.timestamp.isoformat(),
                    "symbol": fill.symbol,
                    "side": fill.side,
                    "quantity": fill.quantity,
                    "price": _round_money(fill.price),
                    "fees": _round_money(fill.fees),
                    "reason": fill.reason,
                }
                for fill in new_fills
            ],
            "closed_trades": [
                {
                    "symbol": trade.symbol,
                    "side": trade.side,
                    "entry_time": trade.entry_time.isoformat(),
                    "exit_time": trade.exit_time.isoformat(),
                    "quantity": trade.quantity,
                    "entry_price": _round_money(trade.entry_price),
                    "exit_price": _round_money(trade.exit_price),
                    "gross_pnl": _round_money(trade.gross_pnl),
                    "net_pnl": _round_money(trade.net_pnl),
                    "fees": _round_money(trade.fees),
                    "exit_reason": trade.exit_reason,
                }
                for trade in new_trades
            ],
        }
        frames.append(frame)

    if bars and config.force_flat_at_close and agent.broker.positions:
        final_bar = bars[-1]
        agent._close_all_positions(final_bar, "final_flatten")
        final_state = agent.broker.mark_to_market(agent.latest_marks)
        new_fills = agent.broker.fills[previous_fill_count:]
        new_trades = agent.broker.trades[previous_trade_count:]
        frames.append(
            {
                "timestamp": final_bar.timestamp.isoformat(),
                "bar": {
                    "symbol": final_bar.symbol,
                    "open": final_bar.open,
                    "high": final_bar.high,
                    "low": final_bar.low,
                    "close": final_bar.close,
                },
                "portfolio": {
                    "equity": _round_money(final_state.equity),
                    "cash": _round_money(final_state.cash),
                    "realized_pnl": _round_money(final_state.realized_pnl),
                    "unrealized_pnl": _round_money(final_state.unrealized_pnl),
                    "drawdown_pct": round(final_state.drawdown * 100, 2),
                    "peak_equity": _round_money(final_state.peak_equity),
                    "positions": [],
                },
                "signals": [_signal_payload(signal) for signal in sorted(agent.latest_signals.values(), key=lambda item: item.symbol)],
                "fills": [
                    {
                        "timestamp": fill.timestamp.isoformat(),
                        "symbol": fill.symbol,
                        "side": fill.side,
                        "quantity": fill.quantity,
                        "price": _round_money(fill.price),
                        "fees": _round_money(fill.fees),
                        "reason": fill.reason,
                    }
                    for fill in new_fills
                ],
                "closed_trades": [
                    {
                        "symbol": trade.symbol,
                        "side": trade.side,
                        "entry_time": trade.entry_time.isoformat(),
                        "exit_time": trade.exit_time.isoformat(),
                        "quantity": trade.quantity,
                        "entry_price": _round_money(trade.entry_price),
                        "exit_price": _round_money(trade.exit_price),
                        "gross_pnl": _round_money(trade.gross_pnl),
                        "net_pnl": _round_money(trade.net_pnl),
                        "fees": _round_money(trade.fees),
                        "exit_reason": trade.exit_reason,
                    }
                    for trade in new_trades
                ],
            }
        )

    final_results = agent.run([])
    summary = {
        key: value
        for key, value in final_results.items()
        if key not in {"trades", "fills"}
    }
    summary["fills_count"] = len(agent.broker.fills)
    summary["closed_trades_count"] = len(agent.broker.trades)

    return {
        "config": {
            "initial_capital": config.initial_capital,
            "symbols": config.symbols,
            "min_signal_confidence": config.min_signal_confidence,
            "max_position_pct": config.max_position_pct,
            "stop_loss_pct": config.stop_loss_pct,
            "take_profit_pct": config.take_profit_pct,
            "daily_loss_limit_pct": config.daily_loss_limit_pct,
            "portfolio_drawdown_limit_pct": config.portfolio_drawdown_limit_pct,
        },
        "summary": summary,
        "frames": frames,
    }
