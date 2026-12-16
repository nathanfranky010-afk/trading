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
