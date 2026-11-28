"""Approved indicator formulas. A missing close or a broken bucket resets the state.

Prices stay Decimal. A short window, a gap, or an undefined ratio is None.
Zero average gain and zero average loss is None, not 50: the ratio is undefined,
and this warehouse does not invent a neutral RSI.
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Sequence

VERSION = "btas-indicators-v1"


def ema(closes: Sequence[Decimal | None], length: int) -> list[Decimal | None]:
    """EMA seeded with the SMA of the first `length` closes. `a = 2 / (length + 1)`."""
    if length < 1:
        raise ValueError("length")
    alpha = Decimal(2) / Decimal(length + 1)
    one = Decimal(1)
    out: list[Decimal | None] = []
    window: list[Decimal] = []
    value: Decimal | None = None
    for close in closes:
        if close is None:
            window = []
            value = None
            out.append(None)
            continue
        if value is None:
            window.append(close)
            if len(window) < length:
                out.append(None)
                continue
            value = sum(window, Decimal(0)) / Decimal(length)
            window = []
            out.append(value)
            continue
        value = alpha * close + (one - alpha) * value
        out.append(value)
    return out


def rsi(closes: Sequence[Decimal | None], length: int) -> list[Decimal | None]:
    """Wilder RSI. A gap restarts the warm-up. Zero loss is 100. Zero gain and loss is None."""
    if length < 1:
        raise ValueError("length")
    out: list[Decimal | None] = [None] * len(closes)
    run: list[tuple[int, Decimal]] = []

    def flush() -> None:
        if len(run) <= length:
            return
        gains: list[Decimal] = []
        losses: list[Decimal] = []
        for earlier, later in zip(run, run[1:]):
            delta = later[1] - earlier[1]
            gains.append(delta if delta > 0 else Decimal(0))
            losses.append(-delta if delta < 0 else Decimal(0))
        width = Decimal(length)
        avg_gain = sum(gains[:length], Decimal(0)) / width
        avg_loss = sum(losses[:length], Decimal(0)) / width
        out[run[length][0]] = _rsi(avg_gain, avg_loss)
        for offset, (gain, loss) in enumerate(zip(gains[length:], losses[length:]), start=length):
            avg_gain = (avg_gain * (width - 1) + gain) / width
            avg_loss = (avg_loss * (width - 1) + loss) / width
            out[run[offset + 1][0]] = _rsi(avg_gain, avg_loss)

    for index, close in enumerate(closes):
        if close is None:
            flush()
            run = []
            continue
        run.append((index, close))
    flush()
    return out


def macd(
    closes: Sequence[Decimal | None], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[list[Decimal | None], list[Decimal | None], list[Decimal | None]]:
    """Line is EMA(fast) minus EMA(slow). Signal is the EMA of that line. Histogram is line minus signal."""
    if fast >= slow:
        raise ValueError("macd fast must be shorter than slow")
    fast_ema = ema(closes, fast)
    slow_ema = ema(closes, slow)
    line = [None if left is None or right is None else left - right for left, right in zip(fast_ema, slow_ema)]
    signal_line = ema(line, signal)
    histogram = [
        None if item is None or mark is None else item - mark for item, mark in zip(line, signal_line)
    ]
    return line, signal_line, histogram


def bollinger(
    closes: Sequence[Decimal | None], length: int, deviations: Decimal
) -> list[tuple[Decimal, Decimal, Decimal] | None]:
    """Middle is the SMA. Bands use the population standard deviation. A NULL close in the window is NULL."""
    if length < 1 or deviations <= 0:
        raise ValueError("bollinger")
    out: list[tuple[Decimal, Decimal, Decimal] | None] = []
    for index in range(len(closes)):
        if index + 1 < length:
            out.append(None)
            continue
        window = list(closes[index + 1 - length : index + 1])
        if any(value is None for value in window):
            out.append(None)
            continue
        values = [value for value in window if value is not None]
        middle = sum(values, Decimal(0)) / Decimal(length)
        variance = sum((value - middle) ** 2 for value in values) / Decimal(length)
        spread = deviations * _sqrt(variance)
        out.append((middle, middle + spread, middle - spread))
    return out


def atr(
    highs: Sequence[Decimal | None],
    lows: Sequence[Decimal | None],
    closes: Sequence[Decimal | None],
    length: int,
) -> list[Decimal | None]:
    """Wilder ATR. The first true range in a run is high minus low. A gap restarts the warm-up."""
    if length < 1 or not (len(highs) == len(lows) == len(closes)):
        raise ValueError("atr")
    out: list[Decimal | None] = [None] * len(closes)
    run: list[tuple[int, Decimal]] = []

    def flush() -> None:
        if len(run) < length:
            return
        width = Decimal(length)
        average = sum((item[1] for item in run[:length]), Decimal(0)) / width
        out[run[length - 1][0]] = average
        for item in run[length:]:
            average = (average * (width - 1) + item[1]) / width
            out[item[0]] = average

    previous: Decimal | None = None
    for index, (high, low, close) in enumerate(zip(highs, lows, closes)):
        if high is None or low is None or close is None:
            flush()
            run = []
            previous = None
            continue
        if previous is None:
            true_range = high - low
        else:
            true_range = max(high - low, abs(high - previous), abs(low - previous))
        run.append((index, true_range))
        previous = close
    flush()
    return out


def _rsi(avg_gain: Decimal, avg_loss: Decimal) -> Decimal | None:
    if avg_gain == 0 and avg_loss == 0:
        return None
    if avg_loss == 0:
        return Decimal(100)
    rs = avg_gain / avg_loss
    return Decimal(100) - (Decimal(100) / (Decimal(1) + rs))


def _sqrt(value: Decimal) -> Decimal:
    if value == 0:
        return Decimal(0)
    estimate = Decimal(str(math.sqrt(float(value))))
    two = Decimal(2)
    for _ in range(12):
        estimate = (estimate + value / estimate) / two
    return estimate
