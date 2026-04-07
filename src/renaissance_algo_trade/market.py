from __future__ import annotations

import csv
import math
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path

from .models import Bar


IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def load_bars_from_csv(path: str | Path) -> list[Bar]:
    bars: list[Bar] = []
    with Path(path).open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            bars.append(
                Bar(
                    timestamp=datetime.fromisoformat(row["timestamp"]).astimezone(IST),
                    symbol=row["symbol"],
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                )
            )
    return sorted(bars, key=lambda bar: (bar.timestamp, bar.symbol))


def generate_sample_bars(
    symbols: Iterable[str],
    start_date: date,
    sessions: int,
    interval_minutes: int,
) -> list[Bar]:
    bars: list[Bar] = []
    session_open = time(hour=9, minute=15)
    bars_per_day = ((15 * 60 + 30) - (9 * 60 + 15)) // interval_minutes

    for symbol_index, symbol in enumerate(symbols):
        base_price = 1_000 + (symbol_index * 350)
        for session_offset in range(sessions):
            day = start_date + timedelta(days=session_offset)
            session_start = datetime.combine(day, session_open, tzinfo=IST)
            for bar_idx in range(bars_per_day):
                timestamp = session_start + timedelta(minutes=bar_idx * interval_minutes)
                wave = math.sin((bar_idx + 1 + symbol_index) / 3.0) * 8.0
                drift = ((session_offset + 1) * 0.9) + (bar_idx * 0.18)
                mean_pull = math.cos((bar_idx + session_offset + symbol_index) / 5.0) * 4.5
                close = base_price + drift + wave + mean_pull
                open_price = close - math.sin(bar_idx / 2.0)
                high = max(open_price, close) + 2.4
                low = min(open_price, close) - 2.1
                volume = 50_000 + (bar_idx * 230) + (symbol_index * 1_100)
                bars.append(
                    Bar(
                        timestamp=timestamp,
                        symbol=symbol,
                        open=round(open_price, 2),
                        high=round(high, 2),
                        low=round(low, 2),
                        close=round(close, 2),
                        volume=round(volume, 0),
                    )
                )
    return sorted(bars, key=lambda bar: (bar.timestamp, bar.symbol))


def save_bars_to_csv(path: str | Path, bars: list[Bar]) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["timestamp", "symbol", "open", "high", "low", "close", "volume"]
        )
        writer.writeheader()
        for bar in bars:
            writer.writerow(
                {
                    "timestamp": bar.timestamp.isoformat(),
                    "symbol": bar.symbol,
                    "open": f"{bar.open:.2f}",
                    "high": f"{bar.high:.2f}",
                    "low": f"{bar.low:.2f}",
                    "close": f"{bar.close:.2f}",
                    "volume": f"{bar.volume:.0f}",
                }
            )


def current_ist_date() -> date:
    return datetime.now(IST).date()
