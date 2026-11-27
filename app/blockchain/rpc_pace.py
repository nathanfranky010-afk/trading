"""Observed chain-read durations. An empty sample stays unmeasured."""

from __future__ import annotations

from app.collectors.continuity import percentile

_SAMPLES: list[tuple[str, float]] = []
_LIMIT = 512


def observe(method: str, seconds: float) -> None:
    if seconds < 0:
        return
    _SAMPLES.append((method, seconds))
    if len(_SAMPLES) > _LIMIT:
        del _SAMPLES[: len(_SAMPLES) - _LIMIT]


def samples() -> tuple[tuple[str, float], ...]:
    return tuple(_SAMPLES)


def clear() -> None:
    _SAMPLES.clear()


def pace(durations: list[float], *, blocks: int, elapsed_seconds: float, retries: int) -> dict[str, float | int] | None:
    """p50, p95, and committed blocks per minute from measured durations. None without a sample."""
    if not durations or blocks < 0 or elapsed_seconds <= 0 or retries < 0:
        return None
    return {
        "p50_seconds": percentile(durations, 50),
        "p95_seconds": percentile(durations, 95),
        "retries": retries,
        "blocks_per_minute": blocks / elapsed_seconds * 60,
    }
