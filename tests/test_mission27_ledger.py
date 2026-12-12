"""Ledger recovery stays NOT_EVALUATED. No balance is adjusted. The write rolls back."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import Session

from app.backtesting.disaster import LEDGER_VERSION, record_ledger
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 23, 17, 29, tzinfo=timezone.utc)


def test_ledger_recovery_stays_unevaluated(recovery_session: Session) -> None:
    with pytest.raises(ConfigError, match="operator"):
        record_ledger(recovery_session, "  ", WHEN)
    row = record_ledger(recovery_session, "research-operator", WHEN)
    again = record_ledger(recovery_session, "research-operator", WHEN)
    assert again.id == row.id
    assert row.rule_version == LEDGER_VERSION and row.state == "NOT_EVALUATED"
    assert row.paper_accounts == 0 and row.paper_entries == 0
    assert row.paper_fills == 0 and row.paper_orders == 0 and row.risk_decisions == 0
    assert row.balance_adjusted is False
    assert "no balance was adjusted" in row.evidence
    assert row.execution_enabled is False and row.result_is_performance is False
