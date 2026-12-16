"""Inline validation is the paper policy, and it stays off with the flag."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from app.config.loader import load_config
from app.realtime.policy import apply_inline, bind_inline


def test_inline_policy_defaults_off() -> None:
    settings = load_config(require_database=False, environ={}, env_file=Path("/tmp/btis-no-such-env-file"))
    assert settings.realtime.inline_policy is False
    moment = datetime(2026, 12, 16, tzinfo=timezone.utc)

    class Session:
        def scalars(self, _statement):
            raise AssertionError("the paper policy was queried")

    assert apply_inline(Session(), settings, moment, 10) == 0


def test_inline_uses_the_paper_auto_validate_pass(monkeypatch) -> None:
    seen = []

    def apply(session, account_id, now, watermark=None, max_lag_blocks=0):
        seen.append((account_id, watermark, max_lag_blocks))
        return 2

    monkeypatch.setattr("app.paper.policy_validate.apply_new_signal_policy", apply)
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_INLINE_POLICY": "true"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    settings.paper.follow.max_lag_blocks = 40
    moment = datetime(2026, 12, 16, tzinfo=timezone.utc)

    class Session:
        def scalars(self, _statement):
            class Result:
                def all(self):
                    return [SimpleNamespace(id=7, mode="REALTIME_PAPER")]

            return Result()

    with bind_inline(settings):
        assert apply_inline(Session(), settings, moment, 900) == 2
    assert seen == [(7, 900, 40)]


def test_actionable_is_recorded_on_the_signal_block(monkeypatch) -> None:
    noted = []
    monkeypatch.setattr("app.realtime.latency.note", lambda block, stage: noted.append((block, stage)))
    monkeypatch.setattr("app.paper.policy_validate.apply_new_signal_policy", lambda *_args, **_kwargs: 1)
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_INLINE_POLICY": "true"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )

    from app.database.models.btss import StrategySignal

    signal = StrategySignal(
        signal_id="sig",
        run_id=1,
        version_id=1,
        lifecycle_id=1,
        netuid=1,
        action="BUY",
        score_is_probability=False,
        as_of_block=113,
        as_of=datetime(2026, 12, 16, tzinfo=timezone.utc),
        data_quality="complete",
        validation_status="VALIDATED",
        execution_enabled=False,
        input_version="btss-publish-v5",
    )

    class Session:
        new = ()
        dirty = (signal,)

        def scalars(self, _statement):
            class Result:
                def all(self):
                    return []

            return Result()

    with bind_inline(settings):
        apply_inline(Session(), settings, datetime(2026, 12, 16, tzinfo=timezone.utc), 124)
    assert noted == [(113, "actionable")]


def test_a_second_pass_leaves_an_already_validated_signal() -> None:
    from datetime import timedelta

    from app.core.errors import ConfigError
    from app.paper.policy_validate import _validate_once

    class Row:
        validation_status = "VALIDATED"

    class Session:
        def get(self, _model, _key):
            return Row()

    assert _validate_once(Session(), "sig", datetime(2026, 12, 16, 1, tzinfo=timezone.utc), datetime(2026, 12, 16, tzinfo=timezone.utc)) is False

    class Open:
        validation_status = "UNVALIDATED"

    class OpenSession:
        def get(self, _model, _key):
            return Open()

    def raise_done(*_args, **_kwargs):
        raise ConfigError("already_validated")

    import app.paper.policy_validate as policy_validate

    original = policy_validate.validate_signal
    policy_validate.validate_signal = raise_done
    try:
        assert _validate_once(
            OpenSession(),
            "sig",
            datetime(2026, 12, 16, tzinfo=timezone.utc) + timedelta(hours=24),
            datetime(2026, 12, 16, tzinfo=timezone.utc),
        ) is False
    finally:
        policy_validate.validate_signal = original
