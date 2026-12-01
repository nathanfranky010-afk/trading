"""Beginner setup stays explicit, and a test environment refuses the production database."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.api.setup_page import _arm_form, _policy_form, render_setup
from app.config.loader import paper_database_url, research_database_url
from app.core.errors import ConfigError
from app.setup.wizard import evidence_note, max_buy_tao, order_fits, write_paper_account

MISSING = "/tmp/btis-no-such-env-file"


def test_beginner_preset_fits_and_a_one_tao_opening_does_not() -> None:
    assert max_buy_tao(Decimal("100"), Decimal("0.01"), Decimal("0.05")) == 20
    assert order_fits(Decimal("100"), 1, Decimal("0.01"), Decimal("0.05")) is None
    blocked = order_fits(Decimal("1"), 1, Decimal("0.01"), Decimal("0.05"))
    assert blocked is not None and "0 TAO" in blocked


def test_evidence_note_is_plain_and_the_launcher_file_is_only_a_name(tmp_path) -> None:
    note = evidence_note("momentum", "v1", 4, "completed", 10, 20)
    assert "://" not in note
    assert "backtest 4" in note
    path = write_paper_account("paper", tmp_path)
    assert path.read_text(encoding="utf-8") == "paper\n"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    with pytest.raises(ConfigError):
        write_paper_account("has a space", tmp_path)


def test_the_wizard_defaults_follow_new_blocks_and_leaves_validation_off() -> None:
    account = render_setup(None, step="account", account_id=None)
    assert account.status == 200
    assert 'name="mode" value="REALTIME_PAPER"' in account.body
    assert "Beginner" in account.body
    assert 'name="execution_enabled"' not in account.body
    assert "Confirm this arming" not in account.body

    class Empty:
        def get(self, *_args):
            return None

    policy = _policy_form(Empty(), SimpleNamespace(id=3))
    assert 'name="auto"' in policy
    assert "checked" not in policy
    arm = _arm_form(SimpleNamespace(id=3, name="paper"))
    assert "Confirm this arming" in arm
    assert "execution_enabled" not in arm or "stays off" in arm
    assert 'name="execution_enabled"' not in arm


def test_a_test_environment_shares_one_database_and_refuses_btis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BTIS_ENV_FILE", MISSING)
    monkeypatch.setenv("BTIS_ENVIRONMENT", "test")
    monkeypatch.delenv("BTIS_RESEARCH_DATABASE_URL", raising=False)
    monkeypatch.delenv("BTIS_TEST_DATABASE_URL", raising=False)
    monkeypatch.delenv("BTIS_PAPER_DATABASE_URL", raising=False)
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://writer@127.0.0.1/btis_test")
    assert research_database_url().endswith("/btis_test")
    assert paper_database_url().endswith("/btis_test")
    monkeypatch.setenv("BTIS_DATABASE_URL", "postgresql://writer:secret@127.0.0.1/btis")
    with pytest.raises(ConfigError, match="btis"):
        paper_database_url()
    with pytest.raises(ConfigError, match="_test"):
        research_database_url()
