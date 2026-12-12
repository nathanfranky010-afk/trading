"""Version 0 stores one research configuration. The write rolls back with the test."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.errors import ConfigError
from app.database.models import CollectionJob, SubnetLifecycle
from app.database.models.btss import Strategy, StrategyParameter, StrategyRun, StrategySignal, StrategyVersion
from app.strategy.configuration import load_configuration, save_configuration
from app.strategy.momentum import MomentumStrategy

WHEN = datetime(2026, 11, 25, 18, tzinfo=timezone.utc)
HYPOTHESIS = "Fast EMA above the slow EMA, with positive flow, may continue."


def test_version_zero_is_rewritten_and_a_signal_locks_it() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    try:
        session = Session(bind=connection)
        job = session.get(CollectionJob, 1)
        cursor = None if job is None else job.cursor
        with pytest.raises(ConfigError, match="15m or 1h"):
            save_configuration(session, "capital_flow", {"windows": ["5m"]}, hypothesis=HYPOTHESIS, origin="HUMAN", saved_at=WHEN)
        with pytest.raises(ConfigError, match="missing parameter"):
            save_configuration(session, "liquidity", {}, hypothesis=HYPOTHESIS, origin="HUMAN", saved_at=WHEN)
        assert session.get(Strategy, "capital_flow") is None
        first = save_configuration(session, "momentum", {}, hypothesis=HYPOTHESIS, origin="HUMAN", saved_at=WHEN)
        assert first.version == "0"
        assert first.config_hash == MomentumStrategy().validate_config({})
        assert first.hypothesis == HYPOTHESIS
        assert first.origin == "HUMAN"
        assert first.parent_version_id is None
        strategy = session.get(Strategy, "momentum")
        assert strategy is not None
        assert strategy.status == "RESEARCH"
        assert strategy.validation_status == "UNVALIDATED"
        stored = load_configuration(session, "momentum")
        assert stored is not None
        assert stored.version_id == first.id
        assert stored.normalized.canonical == first.config_hash
        parameter_ids = set(session.scalars(select(StrategyParameter.id).where(StrategyParameter.version_id == first.id)))
        again = save_configuration(session, "momentum", {}, hypothesis=HYPOTHESIS, origin="HUMAN", saved_at=WHEN)
        assert again.id == first.id
        assert set(session.scalars(select(StrategyParameter.id).where(StrategyParameter.version_id == first.id))) == parameter_ids
        rewritten = save_configuration(
            session,
            "momentum",
            {"ema_fast": 10},
            hypothesis=HYPOTHESIS,
            origin="HUMAN",
            saved_at=datetime(2026, 11, 25, 19, tzinfo=timezone.utc),
        )
        assert rewritten.id == first.id
        assert rewritten.created_at == WHEN
        assert rewritten.config_hash != MomentumStrategy().validate_config({})
        assert load_configuration(session, "momentum").normalized.parameters["ema_fast"] == 10
        assert session.scalar(select(func.count()).select_from(StrategyVersion).where(StrategyVersion.strategy_id == "momentum")) == 1
        lifecycle_id = session.scalar(select(func.min(SubnetLifecycle.id)))
        assert lifecycle_id is not None
        run = StrategyRun(version_id=first.id, evaluated_at=WHEN, watermark_block=1, status="completed")
        session.add(run)
        session.flush()
        session.add(
            StrategySignal(
                signal_id="configuration-lock",
                run_id=run.id,
                version_id=first.id,
                lifecycle_id=lifecycle_id,
                netuid=1,
                action="HOLD",
                signal_score=None,
                score_is_probability=False,
                as_of_block=1,
                as_of=WHEN,
                reference_price_rao=None,
                entry_quote_rao=None,
                data_quality="incomplete",
                validation_status="UNVALIDATED",
                execution_enabled=False,
                reasons=["configuration-lock"],
                input_version="btss-configuration-test",
            )
        )
        session.flush()
        with pytest.raises(ConfigError, match="signals_stored"):
            save_configuration(session, "momentum", {"ema_fast": 8}, hypothesis=HYPOTHESIS, origin="HUMAN", saved_at=WHEN)
        assert load_configuration(session, "momentum").normalized.parameters["ema_fast"] == 10
        same = save_configuration(session, "momentum", {"ema_fast": 10}, hypothesis=HYPOTHESIS, origin="HUMAN", saved_at=WHEN)
        assert same.id == first.id
        assert session.get(CollectionJob, 1).cursor == cursor
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def test_legacy_reversion_parameters_and_explicit_research_challenger_stay_separate():
    from app.database.models.btss import StrategySelection
    from app.strategy.configuration import load_version
    from app.strategy.lineage import append_configuration
    from app.strategy.mean_reversion import INVALIDATION_EXIT, RECOVERY_EXIT
    from tests.test_paper_capital_postgres import _test_store
    from tests.test_paper_exit_gates import _lifecycle, _signal

    name = "mean_reversion"
    metadata = dict(hypothesis="Compare invalidation against the recovery exit.", origin="HUMAN", saved_at=WHEN)
    with _test_store() as engine, Session(engine) as session, session.begin():
        original = save_configuration(session, name, {}, **metadata)
        # Reproduce a genuine old row with no exit_policy parameter and a pinned signal.
        session.delete(session.scalars(select(StrategyParameter).where(
            StrategyParameter.version_id == original.id, StrategyParameter.name == "exit_policy",
        )).one())
        session.add(StrategyRun(version_id=original.id, evaluated_at=WHEN, status="completed"))
        session.flush()
        _signal(session, original, _lifecycle(session), "legacy-reversion", "HOLD", WHEN)
        legacy = load_version(session, original.id).normalized
        assert legacy.canonical == original.config_hash
        assert legacy.parameters["exit_policy"] == RECOVERY_EXIT
        challenger = append_configuration(session, name, {"exit_policy": INVALIDATION_EXIT}, **metadata)
        assert challenger.parent_version_id == original.id and challenger.config_hash != original.config_hash
        assert load_version(session, original.id).normalized.canonical == legacy.canonical
        assert load_version(session, challenger.id).normalized.parameters["exit_policy"] == INVALIDATION_EXIT
        assert session.get(StrategySelection, name) is None
