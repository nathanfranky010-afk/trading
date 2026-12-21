"""Wake paper when a signal becomes actionable, and refuse a quote from before the decision."""

from __future__ import annotations

import contextvars
import json
import logging

_NOTIFY = contextvars.ContextVar("btis_paper_notify", default=False)
SIGNAL_CHANNEL = "btis:rt:signal"
log = logging.getLogger("btis.realtime")


def quote_follows_decision(quote_block: int, decision_block: int) -> bool:
    """A fill may use this quote only when its block is the decision block or a later one."""
    return int(quote_block) >= int(decision_block)


def paper_notify_enabled() -> bool:
    return bool(_NOTIFY.get())


def bind_paper(settings):
    realtime = getattr(settings, "realtime", None)
    enabled = bool(
        realtime is not None
        and realtime.enabled
        and getattr(realtime, "paper_on_signal", False)
        and realtime.redis_url
    )
    from app.realtime.latency import bind_trace

    return _NOTIFY.set(enabled), bind_trace(settings)


def unbind_paper(token) -> None:
    from app.realtime.latency import unbind_trace

    notify, trace = token
    unbind_trace(trace)
    _NOTIFY.reset(notify)


def announce_signal(settings, signal_id: str, block_number: int) -> None:
    """Publish from the process that validated the signal. The paper process only listens."""
    realtime = getattr(settings, "realtime", None)
    if realtime is None or not realtime.enabled or not getattr(realtime, "paper_on_signal", False):
        return
    url = getattr(realtime, "redis_url", None)
    if not url:
        return
    try:
        from app.realtime.sync import _load_redis, connect

        connect(_load_redis(), url).publish(
            SIGNAL_CHANNEL,
            json.dumps({"signal": signal_id, "block": int(block_number)}, separators=(",", ":")),
        )
    except Exception as exc:
        import logging

        logging.getLogger("btis.realtime").warning("paper notify skipped: %s", type(exc).__name__)


def signal_wait(settings):
    """Block until a signal notice or the interval. None when the flag is off."""
    realtime = getattr(settings, "realtime", None)
    if realtime is None or not realtime.enabled or not getattr(realtime, "paper_on_signal", False) or not realtime.redis_url:
        return None
    from app.realtime.sync import _load_redis, connect

    pubsub = connect(_load_redis(), realtime.redis_url).pubsub(ignore_subscribe_messages=True)
    pubsub.subscribe(SIGNAL_CHANNEL)

    def wait(interval: float) -> None:
        pubsub.get_message(timeout=float(interval))

    return wait


def wake_on_block_enabled(settings) -> bool:
    paper = getattr(settings, "paper", None)
    return bool(getattr(paper, "wake_on_block", False))


def follow_wait(settings):
    """Wait used by follow. The new flag off keeps the existing signal wait.

    Redis errors at subscribe time return None so the loop sleeps the interval.
    """
    if not wake_on_block_enabled(settings):
        return signal_wait(settings)
    realtime = getattr(settings, "realtime", None)
    if realtime is None or not realtime.enabled or not realtime.redis_url:
        return None
    channels = []
    from app.realtime.sync import CHANNEL

    channels.append(CHANNEL)
    if getattr(realtime, "paper_on_signal", False):
        channels.append(SIGNAL_CHANNEL)
    try:
        from app.realtime.sync import _load_redis, connect

        pubsub = connect(_load_redis(), realtime.redis_url).pubsub(ignore_subscribe_messages=True)
        pubsub.subscribe(*channels)
    except Exception as exc:
        log.warning("paper block wait skipped; using the interval: %s", type(exc).__name__)
        return None

    def wait(interval: float) -> None:
        message = pubsub.get_message(timeout=float(interval))
        if message and message.get("type") == "message":
            return

    return wait
