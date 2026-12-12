"""Follow mode jumps a stale paper cursor and does not fill the skipped signals."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.config.loader import load_config, project_root
from app.core.errors import ConfigError
from app.database.models.btps import PaperAccount, PaperAlert, PaperWorker
from app.database.models.btss import StrategySignal
from app.paper.follow import apply_follow_skip, plan_follow_skip, signal_is_stale
from app.paper.signal import propose
from app.risk.decision import Policy

WHEN = datetime(2026, 12, 6, 19, tzinfo=timezone.utc)


def test_a_far_cursor_jumps_and_records_the_skip_without_a_fill() -> None:
    plan = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=4000,
        head_signal="z",
        skipped=1536,
        max_lag_blocks=50,
        skip_ahead=True,
        follow=True,
    )
    assert plan is not None
    assert plan.reason == "lag"
    worker = SimpleNamespace(account_id=34, last_block=100, last_signal_id="a", updated_at=None, execution_enabled=False)
    session = _Session()
    apply_follow_skip(session, worker, plan, WHEN)  # type: ignore[arg-type]
    assert worker.last_block == 4000
    assert worker.last_signal_id == "z"
    assert worker.execution_enabled is False
    assert len(session.added) == 1
    alert = session.added[0]
    assert isinstance(alert, PaperAlert)
    assert alert.code == "skip_ahead"
    assert alert.account_id == 34
    assert "from_block=100" in alert.message
    assert "to_block=4000" in alert.message
    assert "skipped=1536" in alert.message
    assert "reason=lag" in alert.message
    assert session.orders == []


def test_a_jump_stops_on_the_bar_before_an_untried_validated_buy() -> None:
    plan = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=4000,
        head_signal="z",
        skipped=0,
        max_lag_blocks=150,
        skip_ahead=True,
        follow=True,
        anchor_block=3900,
        anchor_signal="buy",
    )
    assert plan is not None
    assert plan.to_block == 3899
    assert plan.to_signal_id == ""
    assert plan.reason == "lag"
    passed = plan_follow_skip(
        cursor_block=4000,
        cursor_signal="z",
        head_block=5000,
        head_signal="head",
        skipped=0,
        max_lag_blocks=150,
        skip_ahead=True,
        follow=True,
        anchor_block=3800,
        anchor_signal="old",
    )
    assert passed is not None
    assert passed.to_block == 5000
    assert passed.to_signal_id == "head"
    unchanged = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=4000,
        head_signal="z",
        skipped=12,
        max_lag_blocks=150,
        skip_ahead=True,
        follow=True,
    )
    assert unchanged is not None
    assert unchanged.to_block == 4000
    assert unchanged.to_signal_id == "z"


def test_a_close_cursor_and_a_disabled_switch_do_not_skip() -> None:
    close = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=150,
        head_signal="z",
        skipped=4,
        max_lag_blocks=50,
        skip_ahead=True,
        follow=True,
    )
    assert close is None
    exact = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=150,
        head_signal="z",
        skipped=4,
        max_lag_blocks=50,
        skip_ahead=True,
        follow=True,
    )
    assert exact is None
    off = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=4000,
        head_signal="z",
        skipped=1536,
        max_lag_blocks=50,
        skip_ahead=False,
        follow=True,
    )
    assert off is None
    once = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=4000,
        head_signal="z",
        skipped=1536,
        max_lag_blocks=50,
        skip_ahead=True,
        follow=False,
    )
    assert once is None


def test_an_old_signal_behind_the_cursor_cannot_fill(monkeypatch) -> None:
    assert signal_is_stale(4000, "z", 100, "old") is True
    assert signal_is_stale(4000, "z", 4000, "z") is True
    assert signal_is_stale(4000, "z", 4001, "new") is False
    signal = SimpleNamespace(as_of_block=100, signal_id="old", action="BUY")
    account = SimpleNamespace(mode="REALTIME_PAPER")
    worker = SimpleNamespace(last_block=4000, last_signal_id="z")
    session = _Session(account=account, worker=worker, signal=signal)
    monkeypatch.setattr("app.paper.signal.lock_account_for_posting", lambda *_: account)
    monkeypatch.setattr("app.paper.signal._previous_sized_buy", lambda *_: None)
    result = propose(session, Policy(), 34, "old", WHEN, 1_000_000_000, None)  # type: ignore[arg-type]
    assert result.reason == "stale_signal"
    assert result.decision is None
    assert result.execution_enabled is False
    assert session.added == []


def test_follow_defaults_and_env_override(tmp_path) -> None:
    settings = load_config(project_root() / "config" / "base.yaml", require_database=False, environ={}, env_file=tmp_path / "missing")
    assert settings.paper.follow.max_lag_blocks == 150
    batch = plan_follow_skip(
        cursor_block=100,
        cursor_signal="a",
        head_block=175,
        head_signal="z",
        skipped=40,
        max_lag_blocks=settings.paper.follow.max_lag_blocks,
        skip_ahead=True,
        follow=True,
    )
    assert batch is None
    assert settings.paper.follow.skip_ahead is True
    changed = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_PAPER_FOLLOW_MAX_LAG_BLOCKS": "10", "BTIS_PAPER_FOLLOW_SKIP_AHEAD": "false"},
        env_file=tmp_path / "missing",
    )
    assert changed.paper.follow.max_lag_blocks == 10
    assert changed.paper.follow.skip_ahead is False
    with pytest.raises(ConfigError):
        load_config(
            project_root() / "config" / "base.yaml",
            require_database=False,
            environ={"BTIS_PAPER_FOLLOW_MAX_LAG_BLOCKS": "nope"},
            env_file=tmp_path / "missing",
        )


class _Session:
    def __init__(self, account=None, worker=None, signal=None) -> None:
        self.account = account
        self.worker = worker
        self.signal = signal
        self.added: list = []
        self.orders: list = []

    def scalar(self, _statement):
        return None  # This cursor fixture contains no completed order.

    def get(self, model, key, *, with_for_update=False):
        if model is PaperAccount:
            return self.account
        if model is PaperWorker:
            return self.worker
        if model is StrategySignal:
            return self.signal
        return None

    def add(self, row) -> None:
        self.added.append(row)
