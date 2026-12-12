"""Historical replay. The clock is the signal block. A later quote does not revise it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.blockchain.runtimes import runtime_profile
from app.blockchain.spec_gate import supported_versions
from app.core.errors import ConfigError
from app.database.models import Block, LiquidityEstimate
from app.database.models.btps import PaperAccount, PaperReplayAttempt, PaperReplayRun
from app.database.models.btss import StrategySignal
from app.paper.boundary import PaperAuthorization
from app.paper.features import spot_features
from app.config.loader import load_config
from app.paper.policy import PaperRiskLimits, apply_policy, stored_policy
from app.analytics.liquidity import MODEL_VERSION as QUOTE_MODEL
from app.risk.store import ensure_policy
from app.paper.readiness import historical_ready
from app.paper.signal import propose
from app.risk.decision import Policy


@dataclass(frozen=True)
class ReplayStep:
    status: str
    processed: int
    reason: str | None
    last_block: int | None
    last_signal_id: str | None
    execution_enabled: bool


def open_replay(
    session: Session,
    account_id: int,
    run_id: str,
    start: int,
    end: int,
    requested_rao: int,
    policy: Policy,
    updated_at: datetime,
    returns: tuple[Decimal, ...] | None = None,
) -> PaperReplayRun:
    """Pin one verified range. The run stays paused and does not arm the worker."""
    if requested_rao <= 0:
        raise ConfigError("amount must be positive")
    identity = run_id.strip()
    if not identity:
        raise ConfigError("run_id")
    ready, reason = historical_ready(session, start, end, min_blocks=1)
    if not ready:
        raise ConfigError(reason)
    account = session.get(PaperAccount, account_id)
    if account is None or account.execution_enabled:
        raise ConfigError("missing_account" if account is None else "execution_disabled")
    if account.mode != "HISTORICAL_REPLAY" or account.run_id != identity:
        raise ConfigError("mode")
    existing = session.get(PaperReplayRun, identity)
    if existing is not None:
        if existing.account_id != account_id or existing.range_start != start or existing.range_end != end:
            raise ConfigError("range")
        if existing.capital_policy is not None or policy.capital is not None:
            if existing.capital_policy != policy.capital_document() or int(existing.requested_rao) != requested_rao:
                raise ConfigError("use a new replay run for a different capital policy or partial exit size")
        return existing
    found = session.scalars(select(Block).where(Block.block_number.between(start, end))).all()
    if any(block.spec_version is None for block in found):
        raise ConfigError("incomplete")
    specs = {int(block.spec_version) for block in found}
    if not specs or specs - set(supported_versions()):
        raise ConfigError("unsupported_runtime")
    formulas = {runtime_profile(spec).stake_formula for spec in specs}
    if len(formulas) != 1:
        raise ConfigError("decoder")
    if policy.capital is not None:
        ensure_policy(session, policy)
    row = PaperReplayRun(
        run_id=identity,
        account_id=account_id,
        status="paused",
        mode="HISTORICAL_REPLAY",
        range_start=start,
        range_end=end,
        requested_rao=requested_rao,
        risk_budget=policy.risk_budget,
        stop_distance=policy.stop_distance,
        dataset_version=None,
        policy_version=policy.version,
        decoder_id=formulas.pop(),
        simulator_version=QUOTE_MODEL if policy.capital is not None else None,
        returns_text=_returns_text(returns),
        last_block=None,
        last_signal_id=None,
        execution_enabled=False,
        updated_at=updated_at,
    )
    apply_policy(row, policy)
    session.add(row)
    session.flush()
    return row


def pause_replay(session: Session, run_id: str, updated_at: datetime) -> str:
    row = _run(session, run_id)
    if row.status == "stopped":
        raise ConfigError("stopped")
    row.status = "paused"
    row.updated_at = updated_at
    session.flush()
    return row.status


def resume_replay(session: Session, run_id: str, updated_at: datetime) -> str:
    row = _run(session, run_id)
    if row.status == "stopped":
        raise ConfigError("stopped")
    row.status = "running"
    row.execution_enabled = False
    row.updated_at = updated_at
    session.flush()
    return row.status


def stop_replay(session: Session, run_id: str, updated_at: datetime) -> str:
    row = _run(session, run_id)
    row.status = "stopped"
    row.execution_enabled = False
    row.updated_at = updated_at
    session.flush()
    return row.status


def step(session: Session, run_id: str, updated_at: datetime, *, limit: int = 100) -> ReplayStep:
    """Visit the next signals at their own block time. A paused or stopped run posts nothing."""
    row = _run(session, run_id)
    if row.status != "running":
        return _step(row, 0, row.status)
    risk = load_config(require_database=False).paper.risk
    policy = stored_policy(
        row,
        PaperRiskLimits(risk.max_open_positions, risk.allow_scale_in, risk.policy_version),
    )
    pinned = _returns(row.returns_text)
    grant = PaperAuthorization(row.mode, row.account_id, row.run_id, False)
    processed = 0
    for signal in _pending(session, row, limit):
        block = session.get(Block, signal.as_of_block)
        if block is None or block.block_time is None:
            row.status = "paused"
            row.updated_at = updated_at
            session.flush()
            return _step(row, processed, "missing_block")
        seen = session.scalar(
            select(PaperReplayAttempt).where(
                PaperReplayAttempt.run_id == row.run_id,
                PaperReplayAttempt.signal_id == signal.signal_id,
            )
        )
        if seen is None:
            mismatch = _simulator(session, row, signal)
            if mismatch is not None:
                reason = mismatch
            else:
                proposal = propose(
                    session,
                    policy,
                    row.account_id,
                    signal.signal_id,
                    block.block_time,
                    int(row.requested_rao),
                    pinned if pinned is not None else spot_features(session, signal.lifecycle_id, signal.as_of_block).returns,
                    authorization=grant,
                )
                reason = proposal.reason
            session.add(
                PaperReplayAttempt(
                    run_id=row.run_id,
                    signal_id=signal.signal_id,
                    block_number=signal.as_of_block,
                    version_id=signal.version_id,
                    reason=reason,
                )
            )
            processed += 1
        row.last_block = signal.as_of_block
        row.last_signal_id = signal.signal_id
        row.updated_at = updated_at
        row.execution_enabled = False
        session.flush()
    return _step(row, processed, None)


def _simulator(session: Session, row: PaperReplayRun, signal: StrategySignal) -> str | None:
    if row.capital_policy is not None:
        # Percentage orders always select the pinned runtime model at the actual input size.
        return None if row.simulator_version == QUOTE_MODEL else "simulator_mismatch"
    direction = {"BUY": "tao_to_alpha", "SELL": "alpha_to_tao", "REDUCE": "alpha_to_tao"}.get(signal.action)
    if direction is None:
        return None
    quote = session.scalars(
        select(LiquidityEstimate)
        .where(
            LiquidityEstimate.lifecycle_id == signal.lifecycle_id,
            LiquidityEstimate.block_number == signal.as_of_block,
            LiquidityEstimate.direction == direction,
            LiquidityEstimate.size_rao == int(row.requested_rao),
            LiquidityEstimate.stale.is_(False),
        )
        .limit(1)
    ).first()
    if quote is None or not quote.model_version:
        return None
    if row.simulator_version is None:
        row.simulator_version = quote.model_version
        return None
    if row.simulator_version != quote.model_version:
        return "simulator_mismatch"
    return None


def _pending(session: Session, row: PaperReplayRun, limit: int) -> list[StrategySignal]:
    statement = (
        select(StrategySignal)
        .where(StrategySignal.as_of_block.between(row.range_start, row.range_end))
        .order_by(StrategySignal.as_of_block, StrategySignal.signal_id)
        .limit(limit)
    )
    if row.last_block is not None:
        statement = statement.where(
            or_(
                StrategySignal.as_of_block > row.last_block,
                and_(
                    StrategySignal.as_of_block == row.last_block,
                    StrategySignal.signal_id > (row.last_signal_id or ""),
                ),
            )
        )
    return list(session.scalars(statement).all())


def _returns_text(returns: tuple[Decimal, ...] | None) -> str | None:
    if not returns:
        return None
    return ",".join(format(value, "f") for value in returns)


def _returns(text: str | None) -> tuple[Decimal, ...] | None:
    if not text:
        return None
    return tuple(Decimal(part) for part in text.split(","))


def _run(session: Session, run_id: str) -> PaperReplayRun:
    row = session.get(PaperReplayRun, run_id, with_for_update=True, populate_existing=True)
    if row is None:
        raise ConfigError("missing_run")
    return row


def _step(row: PaperReplayRun, processed: int, reason: str | None) -> ReplayStep:
    return ReplayStep(row.status, processed, reason, row.last_block, row.last_signal_id, False)
