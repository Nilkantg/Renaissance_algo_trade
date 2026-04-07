from __future__ import annotations

import math
from statistics import fmean, pstdev


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def tanh_normalize(value: float, scale: float = 1.0) -> float:
    if scale == 0:
        return 0.0
    return math.tanh(value / scale)


def momentum_signal(closes: list[float], periods: tuple[int, int, int]) -> float:
    if len(closes) <= max(periods):
        return 0.0
    window = closes[-(max(periods) + 1) :]
    recent_returns: list[float] = []
    for period in periods:
        start = window[-period - 1]
        end = window[-1]
        recent_returns.append((end / start) - 1.0 if start else 0.0)
    volatility = pstdev(recent_returns) or 0.003
    normalized = [tanh_normalize(ret, max(volatility, 0.003)) for ret in recent_returns]
    return fmean(normalized)


def zscore_mean_reversion(closes: list[float], window: int) -> float:
    if len(closes) < window:
        return 0.0
    sample = closes[-window:]
    mean_price = fmean(sample)
    std = pstdev(sample) or 1.0
    zscore = (sample[-1] - mean_price) / std
    return -tanh_normalize(zscore, 1.25)


def rsi(closes: list[float], period: int) -> float:
    if len(closes) <= period:
        return 50.0
    gains: list[float] = []
    losses: list[float] = []
    for idx in range(-period, 0):
        delta = closes[idx] - closes[idx - 1]
        gains.append(max(delta, 0.0))
        losses.append(abs(min(delta, 0.0)))
    avg_gain = fmean(gains) if any(gains) else 0.0
    avg_loss = fmean(losses) if any(losses) else 0.0
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def rsi_confirmation_signal(closes: list[float], period: int) -> float:
    value = rsi(closes, period)
    # Oversold strengthens long bias, overbought strengthens short bias.
    return tanh_normalize(50.0 - value, 12.0)


def bollinger_percent_b_signal(
    closes: list[float], window: int, num_std: float
) -> tuple[float, float]:
    if len(closes) < window:
        return 0.0, 0.5
    sample = closes[-window:]
    mean_price = fmean(sample)
    std = pstdev(sample) or 1.0
    upper = mean_price + (num_std * std)
    lower = mean_price - (num_std * std)
    band_width = upper - lower or 1.0
    percent_b = (sample[-1] - lower) / band_width
    signal = tanh_normalize((0.5 - percent_b) * 3.0, 1.0)
    return signal, percent_b
