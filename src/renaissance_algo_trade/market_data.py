from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime
from typing import Protocol
from urllib.error import URLError
from urllib.request import Request, urlopen

from .market import IST
from .models import Bar


class MarketDataFeed(Protocol):
    def bootstrap_bars(self) -> list[Bar]: ...
    def poll_new_bars(self) -> list[Bar]: ...


class YahooIndiaMarketFeed:
    def __init__(self, symbols: Iterable[str], interval: str = "5m", range_window: str = "5d") -> None:
        self.symbols = list(symbols)
        self.interval = interval
        self.range_window = range_window
        self.last_seen: dict[str, datetime] = {}

    def _request_json(self, url: str) -> dict:
        request = Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json,text/plain,*/*",
            },
        )
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))

    def _symbol_code(self, symbol: str) -> str:
        return f"{symbol}.NS"

    def _load_symbol_bars(self, symbol: str) -> list[Bar]:
        url = (
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{self._symbol_code(symbol)}?interval={self.interval}&range={self.range_window}&includePrePost=false"
        )
        payload = self._request_json(url)
        result = payload["chart"]["result"][0]
        timestamps = result.get("timestamp") or []
        quote = result["indicators"]["quote"][0]

        bars: list[Bar] = []
        for idx, ts in enumerate(timestamps):
            open_price = quote["open"][idx]
            high = quote["high"][idx]
            low = quote["low"][idx]
            close = quote["close"][idx]
            volume = quote["volume"][idx] or 0
            if None in {open_price, high, low, close}:
                continue
            timestamp = datetime.fromtimestamp(ts, tz=IST)
            bars.append(
                Bar(
                    timestamp=timestamp,
                    symbol=symbol,
                    open=float(open_price),
                    high=float(high),
                    low=float(low),
                    close=float(close),
                    volume=float(volume),
                )
            )
        return bars

    def bootstrap_bars(self) -> list[Bar]:
        bars: list[Bar] = []
        for symbol in self.symbols:
            symbol_bars = self._load_symbol_bars(symbol)
            if symbol_bars:
                self.last_seen[symbol] = symbol_bars[-1].timestamp
            bars.extend(symbol_bars)
        return sorted(bars, key=lambda bar: (bar.timestamp, bar.symbol))

    def poll_new_bars(self) -> list[Bar]:
        new_bars: list[Bar] = []
        for symbol in self.symbols:
            symbol_bars = self._load_symbol_bars(symbol)
            if not symbol_bars:
                continue
            cutoff = self.last_seen.get(symbol)
            unseen = [bar for bar in symbol_bars if cutoff is None or bar.timestamp > cutoff]
            if unseen:
                self.last_seen[symbol] = unseen[-1].timestamp
                new_bars.extend(unseen)
        return sorted(new_bars, key=lambda bar: (bar.timestamp, bar.symbol))

