"""Mark a signal actionable at publish when its version is already approved.

Capital, position limits, and the other paper checks still run at fill time.
``execution_enabled`` stays false.
"""

from __future__ import annotations

import contextvars
from contextlib import contextmanager
from datetime import datetime

_ENABLED = contextvars.ContextVar("btis_inline_policy", default=False)


@contextmanager
def bind_inline(settings):
    realtime = getattr(settings, "realtime", None)
    enabled = bool(realtime is not None and getattr(realtime, "inline_policy", False))
    from app.realtime.latency import bind_trace, unbind_trace

    enabled_token = _ENABLED.set(enabled)
    trace_token = bind_trace(settings)
    try:
        yield
    finally:
        unbind_trace(trace_token)
        _ENABLED.reset(enabled_token)


def inline_enabled() -> bool:
    return bool(_ENABLED.get())


def apply_inline(session, settings, moment: datetime, watermark: int | None) -> int:
    """Run the paper auto-validate pass. The flag off does nothing.

    This is `apply_new_signal_policy`, so the opt-in, the since-timestamp, the
    batch limit, the configured hours, the opening-version exit rule, foreign
    reversion stops, and one exit per lifecycle all still apply.
    """
    if not _ENABLED.get():
        return 0
    from sqlalchemy import select

    from app.database.models.btps import PaperAccount
    from app.paper.policy_validate import apply_new_signal_policy

    follow = getattr(getattr(settings, "paper", None), "follow", None)
    lag = 0 if follow is None else int(getattr(follow, "max_lag_blocks", 0) or 0)
    total = 0
    accounts = session.scalars(select(PaperAccount).where(PaperAccount.mode == "REALTIME_PAPER")).all()
    for account in accounts:
        total += int(apply_new_signal_policy(
            session, int(account.id), moment, watermark=watermark, max_lag_blocks=lag,
        ) or 0)
    from app.database.models.btss import StrategySignal
    from app.realtime.latency import note

    for obj in (*getattr(session, "new", ()), *getattr(session, "dirty", ())):
        if isinstance(obj, StrategySignal) and obj.validation_status == "VALIDATED" and obj.as_of_block is not None:
            note(int(obj.as_of_block), "actionable")
    return total
