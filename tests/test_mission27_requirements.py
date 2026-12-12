"""Recovery requirements stay unknown. Objectives stay empty. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.backtesting.disaster import REQUIREMENTS_VERSION, record_requirements
from app.core.errors import ConfigError
from app.database.models import Block
from app.database.models.btbs import RecoveryRequirement

WHEN = datetime(2026, 11, 23, 17, 25, tzinfo=timezone.utc)


def test_recovery_requirements_stay_unknown(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_requirements(recovery_session, "  ", WHEN)
    row = record_requirements(recovery_session, "research-operator", WHEN)
    again = record_requirements(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == REQUIREMENTS_VERSION and row.state == "unknown"
    assert row.block_count == 11_259
    assert row.gap_after_block == 9_544_049 and row.gap_blocks == 5_301
    assert row.paper_accounts == 0 and row.rpo is None and row.rto is None
    assert "recovery point empty" in row.evidence and "recovery time empty" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False


@pytest.mark.parametrize("offsets", [(), (0, 1, 2), (0, 2, 4)], ids=["empty", "contiguous", "two-gaps"])
def test_recovery_refuses_a_missing_or_ambiguous_gap(recovery_session: Session, offsets: tuple[int, ...]) -> None:
    first = recovery_session.scalar(select(Block.block_number).order_by(Block.block_number).limit(1))
    keep = [first + offset for offset in offsets]
    recovery_session.execute(delete(Block).where(Block.block_number.not_in(keep)))

    with pytest.raises(ConfigError, match="^gap$"):
        record_requirements(recovery_session, "research-operator", WHEN)
    assert recovery_session.scalar(select(RecoveryRequirement.id)) is None
