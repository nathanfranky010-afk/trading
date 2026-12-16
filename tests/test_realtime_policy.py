"""Inline validation runs only for an already approved version, and only when the flag is on."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.config.loader import load_config
from app.realtime.policy import bind_inline, mark_actionable, try_inline


def test_inline_policy_defaults_off() -> None:
    settings = load_config(require_database=False, environ={}, env_file=Path("/tmp/btis-no-such-env-file"))
    assert settings.realtime.inline_policy is False
    assert settings.realtime.inline_expiry_hours == 24
    moment = datetime(2026, 12, 16, tzinfo=timezone.utc)
    assert try_inline(object(), "signal", 1, moment) is False


def test_an_unapproved_version_is_not_validated(monkeypatch) -> None:
    monkeypatch.setattr("app.paper.policy_validate.strategy_allows", lambda session, version: "unapproved")
    moment = datetime(2026, 12, 16, tzinfo=timezone.utc)
    assert mark_actionable(object(), "signal", 4, moment, 24) is False


def test_an_approved_version_is_validated_without_execution(monkeypatch) -> None:
    seen = {}

    def allow(session, version):
        return None

    def validate(session, signal_id, operator, expires_at, reviewed_at, approval_version_id=None):
        seen["signal"] = signal_id
        seen["operator"] = operator
        seen["version"] = approval_version_id
        seen["hours"] = (expires_at - reviewed_at).total_seconds() / 3600
        return None

    monkeypatch.setattr("app.paper.policy_validate.strategy_allows", allow)
    monkeypatch.setattr("app.strategy.validation.validate_signal", validate)
    moment = datetime(2026, 12, 16, tzinfo=timezone.utc)
    settings = load_config(
        require_database=False,
        environ={"BTIS_REALTIME_INLINE_POLICY": "true", "BTIS_REALTIME_INLINE_EXPIRY_HOURS": "6"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    with bind_inline(settings):
        assert try_inline(object(), "abc", 9, moment) is True
    assert seen == {"signal": "abc", "operator": "inline-policy", "version": 9, "hours": 6.0}
