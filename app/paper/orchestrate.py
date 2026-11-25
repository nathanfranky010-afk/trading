"""One paper pass. A paused account posts nothing. One refused signal does not stop the next."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btps import PaperReplayRun
from app.paper.account import account_state
from app.paper.readiness import historical_ready
from app.paper.replay import ReplayStep, step
from app.paper.worker import WorkerPass, run_once


def run_account(session: Session, account_id: int, *, limit: int = 100) -> WorkerPass:
    """Run the real-time worker only when that account is armed."""
    state = account_state(session, account_id)
    if state != "ARMED":
        return WorkerPass("paused" if state != "STOPPED" else "stopped", 0, "unarmed", None, None, False)
    return run_once(session, account_id, limit=limit)


def run_replay(session: Session, run_id: str, updated_at: datetime, *, limit: int = 100) -> ReplayStep:
    """Walk one verified range. A gap refuses before any new fill."""
    row = session.get(PaperReplayRun, run_id)
    if row is None:
        raise ConfigError("missing_run")
    ready, reason = historical_ready(session, row.range_start, row.range_end, min_blocks=1)
    if not ready:
        return ReplayStep(row.status, 0, reason, row.last_block, row.last_signal_id, False)
    return step(session, run_id, updated_at, limit=limit)
