"""Per-stage timestamps for one block. Off, nothing is written."""

from __future__ import annotations

import contextvars
import logging
import time

log = logging.getLogger("btis.realtime")

STAGES = (
    "produced",
    "stored",
    "store_updated",
    "evaluated",
    "published",
    "actionable",
    "quoted",
    "filled",
)

_SETTINGS = contextvars.ContextVar("btis_latency_settings", default=None)


def bind_trace(settings):
    return _SETTINGS.set(settings)


def unbind_trace(token) -> None:
    _SETTINGS.reset(token)


def note(block: int, stage: str, at: float | None = None) -> None:
    mark_stage(_SETTINGS.get(), block, stage, at=at)


_CLIENTS: dict[str, object] = {}


def _client(settings):
    url = settings.realtime.redis_url
    client = _CLIENTS.get(url)
    if client is None:
        from app.realtime.sync import _load_redis, connect

        client = connect(_load_redis(), url)
        _CLIENTS[url] = client
    return client


def mark_stage(settings, block: int, stage: str, at: float | None = None) -> None:
    if not _tracing(settings) or stage not in STAGES:
        return
    when = time.time() if at is None else float(at)
    try:
        client = _client(settings)
        client.hset(_key(block), stage, f"{when:.6f}")
        client.expire(_key(block), 7 * 24 * 60 * 60)
        if stage in {"actionable", "filled"}:
            log.info(summary_line(block, _stamps(client.hgetall(_key(block)))))
    except Exception as exc:
        log.warning("latency trace skipped: %s", type(exc).__name__)


def summary_line(block: int, stamps: dict[str, float]) -> str:
    """Durations from block production, or from storage when production is unknown."""
    base = stamps.get("produced", stamps.get("stored"))
    parts = [f"latency block={int(block)}"]
    for stage in STAGES:
        if stage not in stamps or base is None:
            continue
        parts.append(f"{stage}_ms={(stamps[stage] - base) * 1000:.1f}")
    return " ".join(parts)


def _tracing(settings) -> bool:
    realtime = getattr(settings, "realtime", None)
    return bool(
        realtime is not None
        and realtime.enabled
        and getattr(realtime, "trace", False)
        and realtime.redis_url
    )


def _key(block: int) -> str:
    return f"btis:rt:trace:{int(block)}"


def _stamps(raw) -> dict[str, float]:
    found = {}
    for key, value in raw.items():
        if isinstance(key, bytes):
            key = key.decode()
        if isinstance(value, bytes):
            value = value.decode()
        found[str(key)] = float(value)
    return found
