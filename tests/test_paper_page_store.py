"""The paper page keeps real-time accounts on the paper database."""

from types import SimpleNamespace

import pytest

from app.api.app import _review_target, _settings_target
from app.api.btps_page import _accounts, _hidden_store, _mode_select
from app.core.errors import ConfigError
from app.paper.database import database_name, store_for_mode


def test_the_mode_list_starts_empty() -> None:
    blank = _mode_select("")
    assert '<option value="" selected>Choose a mode</option>' in blank
    assert 'value="HISTORICAL_REPLAY" selected' not in blank
    assert 'value="REALTIME_PAPER" selected' not in blank
    chosen = _mode_select("REALTIME_PAPER")
    assert 'value="REALTIME_PAPER" selected' in chosen
    assert 'value="" selected' not in chosen


def test_realtime_settings_use_the_paper_session_and_replay_does_not() -> None:
    research, paper = object(), object()
    assert _settings_target(research, paper, "REALTIME_PAPER", None) == (paper, "paper")
    assert _settings_target(research, paper, "HISTORICAL_REPLAY", None) == (research, "research")
    assert _settings_target(research, None, "REALTIME_PAPER", None) == (research, "paper")
    with pytest.raises(ConfigError, match="mode"):
        _settings_target(research, paper, "", None)
    with pytest.raises(ConfigError, match="btis"):
        _settings_target(research, paper, "REALTIME_PAPER", "paper worker database name must end with _test, not 'btis'")


def test_review_uses_the_open_accounts_database() -> None:
    research, paper = object(), object()
    assert _review_target(research, paper, "paper", None) == (paper, "paper")
    assert _review_target(research, paper, "research", None) == (research, "research")
    with pytest.raises(ConfigError, match="store"):
        _review_target(research, paper, "other", None)
    with pytest.raises(ConfigError, match="_test"):
        _review_target(research, paper, "paper", "paper worker database name must end with _test")


def test_the_account_list_names_both_databases_and_hides_the_password() -> None:
    assert database_name("postgresql://writer:secret@127.0.0.1/btis_test") == "btis_test"
    assert "secret" not in database_name("postgresql://writer:secret@127.0.0.1/btis_research_test")
    with pytest.raises(ConfigError, match="_test"):
        database_name("postgresql://writer:secret@127.0.0.1/btis")
    research = SimpleNamespace(id=1, name="Simba", mode="HISTORICAL_REPLAY", initial_tao_rao=1_000_000_000)
    live = SimpleNamespace(id=1, name="Simba", mode="REALTIME_PAPER", initial_tao_rao=1_000_000_000)
    page = _accounts(
        [
            ("research", "btis_research_test", research),
            ("paper", "btis_test", live),
        ]
    )
    assert "btis_research_test" in page
    assert "btis_test" in page
    assert "store=research" in page
    assert "store=paper" in page
    assert "HISTORICAL_REPLAY" in page
    assert "REALTIME_PAPER" in page
    assert _hidden_store("paper") == '<input type="hidden" name="store" value="paper">'
    assert store_for_mode("REALTIME_PAPER") == "paper"
    assert store_for_mode("HISTORICAL_REPLAY") == "research"
