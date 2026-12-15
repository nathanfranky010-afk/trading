"""A reversion stop sells only the version that opened the position."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.database.models.btss import StrategyRun, StrategyVersion
from app.paper.account import open_account
from app.paper.policy_validate import reversion_stop_from_other_version
from app.paper.signal import _blocked
from tests.test_paper_exit_gates import (
    TAO,
    WHEN,
    _checkpoint,
    _engine,
    _lifecycle,
    _open,
    _signal,
    _tag,
    _version,
)


def test_a_reversion_stop_does_not_close_another_strategy() -> None:
    tag = _tag()
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection, join_transaction_mode="create_savepoint")
                lifecycle = _lifecycle(session)
                account = open_account(session, f"stop-family-{tag}", 100 * TAO, WHEN)
                opener = _version(session, f"mean_reversion-{tag}")
                challenger = _child(session, opener, f"1202-{tag}")
                other = _version(session, f"momentum-{tag}")
                _open(session, account.account_id, opener, lifecycle, f"open-{tag}")
                _checkpoint(session, 20)
                foreign = _stop(session, other, lifecycle, f"foreign-{tag}")
                other_version = _stop(session, challenger, lifecycle, f"other-version-{tag}")
                own = _stop(session, opener, lifecycle, f"own-{tag}")
                recovery = _stop(session, other, lifecycle, f"recovery-{tag}", reason="reversion_exit")
                assert reversion_stop_from_other_version(session, account.account_id, foreign) is True
                assert reversion_stop_from_other_version(session, account.account_id, other_version) is True
                assert reversion_stop_from_other_version(session, account.account_id, own) is False
                assert reversion_stop_from_other_version(session, account.account_id, recovery) is False
                assert _blocked(session, foreign, account.account_id) == "other_strategy_stop"
                assert _blocked(session, other_version, account.account_id) == "other_strategy_stop"
                assert _blocked(session, own, account.account_id) != "other_strategy_stop"
                assert foreign.execution_enabled is False
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def _child(session: Session, parent: StrategyVersion, label: str) -> StrategyVersion:
    row = StrategyVersion(
        strategy_id=parent.strategy_id, version=label, code_hash=label, config_hash=label, created_at=WHEN,
        parent_version_id=parent.id,
    )
    session.add(row)
    session.flush()
    session.add(StrategyRun(version_id=row.id, evaluated_at=WHEN, status="completed"))
    session.flush()
    return row


def _stop(session: Session, version: StrategyVersion, lifecycle_id: int, signal_id: str, reason: str = "reversion_stop"):
    signal = _signal(session, version, lifecycle_id, signal_id, "SELL", WHEN, block=5)
    signal.validation_status = "VALIDATED"
    signal.reasons = [reason]
    session.flush()
    return signal
