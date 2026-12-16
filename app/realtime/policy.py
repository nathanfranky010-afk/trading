"""Mark a signal actionable at publish when its version is already approved.

Capital, position limits, and the other paper checks still run at fill time.
``execution_enabled`` stays false.
"""

from __future__ import annotations

import contextvars
from contextlib import contextmanager
from datetime import datetime, timedelta

_ENABLED = contextvars.ContextVar("btis_inline_policy", default=False)
_HOURS = contextvars.ContextVar("btis_inline_hours", default=24)


@contextmanager
def bind_inline(settings):
    realtime = getattr(settings, "realtime", None)
    enabled = bool(realtime is not None and getattr(realtime, "inline_policy", False))
    hours = 24 if realtime is None else int(getattr(realtime, "inline_expiry_hours", 24) or 24)
    enabled_token = _ENABLED.set(enabled)
    hours_token = _HOURS.set(hours)
    try:
        yield
    finally:
        _ENABLED.reset(enabled_token)
        _HOURS.reset(hours_token)


def inline_enabled() -> bool:
    return bool(_ENABLED.get())


def try_inline(session, signal_id: str, version_id: int | None, moment: datetime) -> bool:
    """Validate one order signal. An unapproved version stays UNVALIDATED."""
    if not _ENABLED.get() or version_id is None:
        return False
    return mark_actionable(session, signal_id, int(version_id), moment, int(_HOURS.get()))


def mark_actionable(session, signal_id: str, version_id: int, moment: datetime, hours: int) -> bool:
    from app.paper.policy_validate import strategy_allows
    from app.strategy.validation import validate_signal

    if strategy_allows(session, int(version_id)) is not None:
        return False
    if hours < 1:
        return False
    validate_signal(
        session,
        signal_id,
        "inline-policy",
        moment + timedelta(hours=int(hours)),
        moment,
        approval_version_id=int(version_id),
    )
    return True
