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
        def get(self, _model, _key, with_for_update=False, populate_existing=False):
            return Row()

    assert _validate_once(Session(), "sig", datetime(2026, 12, 16, 1, tzinfo=timezone.utc), datetime(2026, 12, 16, tzinfo=timezone.utc)) is False

    class Open:
        validation_status = "UNVALIDATED"

    class OpenSession:
        def get(self, _model, _key, with_for_update=False, populate_existing=False):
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


def test_two_sessions_lock_the_signal_before_a_second_validation() -> None:
    """One row lock, one ACTIVE history row, and the first expiry stays."""
    import os
    import threading
    from datetime import timedelta

    import pytest
    from sqlalchemy import select
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import Session

    from app.database.models import Base, SubnetLifecycle
    from app.database.models.btss import BtssBase, SignalHistory, Strategy, StrategyReview, StrategyRun, StrategySignal, StrategyVersion
    from app.paper.policy_validate import _validate_once
    from tests.isolation import isolated_schemas

    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    moment = datetime(2026, 12, 16, 14, tzinfo=timezone.utc)
    first_expiry = moment + timedelta(hours=24)
    second_expiry = moment + timedelta(hours=48)
    with isolated_schemas(url, [Base.metadata, BtssBase.metadata]) as (engine, _schemas):
        with Session(engine) as session:
            life = SubnetLifecycle(
                netuid=7, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            session.add(life)
            session.add(Strategy(id="mean_reversion", name="mean_reversion", status="RESEARCH", validation_status="UNVALIDATED"))
            session.flush()
            version = StrategyVersion(
                strategy_id="mean_reversion", version="0", code_hash="race", config_hash="race", created_at=moment,
            )
            session.add(version)
            session.flush()
            run = StrategyRun(version_id=version.id, evaluated_at=moment, status="completed")
            session.add(run)
            session.flush()
            session.add(StrategyReview(
                version_id=version.id, reviewer="Nathan", status="APPROVED", evidence="race",
                execution_enabled=False, reviewed_at=moment,
            ))
            session.add(StrategySignal(
                signal_id="race",
                run_id=run.id,
                version_id=version.id,
                lifecycle_id=life.id,
                netuid=7,
                action="BUY",
                score_is_probability=False,
                as_of_block=113,
                as_of=moment,
                data_quality="complete",
                validation_status="UNVALIDATED",
                execution_enabled=False,
                input_version="btss-publish-v5",
            ))
            session.commit()
        locked = threading.Event()
        results: dict[str, bool] = {}
        errors: list[BaseException] = []

        def first() -> None:
            try:
                with Session(engine) as session:
                    row = session.get(StrategySignal, "race", with_for_update=True, populate_existing=True)
                    assert row is not None and row.validation_status == "UNVALIDATED"
                    locked.set()
                    threading.Event().wait(0.4)
                    results["first"] = _validate_once(session, "race", first_expiry, moment)
                    session.commit()
            except BaseException as exc:
                errors.append(exc)
                locked.set()

        def second() -> None:
            try:
                assert locked.wait(5)
                with Session(engine) as session:
                    results["second"] = _validate_once(session, "race", second_expiry, moment + timedelta(seconds=1))
                    session.commit()
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        assert not errors
        assert not any(thread.is_alive() for thread in threads)
        assert results["first"] is True
        assert results["second"] is False
        with Session(engine) as session:
            row = session.get(StrategySignal, "race")
            assert row.expires_at == first_expiry
            active = session.scalars(
                select(SignalHistory).where(SignalHistory.signal_id == "race", SignalHistory.state == "ACTIVE")
            ).all()
            assert len(active) == 1
