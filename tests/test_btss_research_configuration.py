"""Settings pages, version history, selected configuration, and the closed learning gate."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.auth.service import Authenticator
from app.backtesting.optimize import HoldoutSealed, TrainView, Row
from app.config.settings import AuthSettings
from app.core.errors import ConfigError
from app.database.models import Block, CollectionJob, SubnetLifecycle
from app.database.models.btss import Strategy, StrategyParameter, StrategySignal, StrategyVersion
from app.strategy.configuration import load_version
from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, StrategyContext, SubnetIdentity
from app.strategy.learning import isolated_search, learning_report, record_candidate, start_experiment, validate_search
from app.strategy.lineage import append_configuration, select_configuration
from app.strategy.ml import chronological_split, fit_baseline
from app.strategy.ml import SampleRow
from app.strategy.momentum import MomentumStrategy
from app.strategy.publish import _resolved, evaluate_saved
from app.strategy.rotation import RotationStrategy
from app.backtesting.optimize import Axis

WHEN = datetime(2026, 11, 25, 19, tzinfo=timezone.utc)
HYPOTHESIS = "Fast EMA above the slow EMA, with positive flow, may continue."


def test_volume_threshold_changes_the_momentum_decision_and_rotation_keeps_four_hours() -> None:
    strategy = MomentumStrategy()
    rising = tuple(range(1, 41))
    volumes = (10,) * 39 + (20,)
    strategy.validate_config({"volume_ratio_min": Decimal("1.5")})
    assert strategy.evaluate(_context(rising, volumes)).action == "BUY"
    strategy.validate_config({"volume_ratio_min": Decimal("3")})
    assert strategy.evaluate(_context(rising, volumes)).reasons == ("gates",)
    assert strategy.evaluate(_context(rising[:10], (10,) * 10)).reasons == ("warmup",)
    rotation = RotationStrategy()
    rotation.validate_config({})
    assert rotation.interval == "4h"
    missing = rotation.evaluate(_context(rising, volumes))
    assert missing.blocked_reason == "missing:universe"
    with pytest.raises(ConfigError):
        fit_baseline((), "unavailable")
    view = TrainView(tuple(Row(block, block) for block in range(1, 5)), train_end=3)
    with pytest.raises(HoldoutSealed):
        view.holdout()
    first = isolated_search(seed=7, budget=5)
    second = isolated_search(seed=7, budget=5)
    assert [(trial.params, trial.score) for trial in first.trials] == [(trial.params, trial.score) for trial in second.trials]
    assert first.holdout_score is None
    train, test = chronological_split(
        tuple(SampleRow(block) for block in (1, 2, 3, 4)),
        train_end=4,
        embargo=1,
        test_start=4,
    )
    assert [row.block_number for row in train] == [1, 2]
    assert [row.block_number for row in test] == [4]
    with pytest.raises(ConfigError, match="objective"):
        validate_search("momentum", {}, (Axis("ema_fast", 8, 10, 2),), frozenset(), method="grid", budget=1, seed=1, objective="set")
    with pytest.raises(ConfigError):
        validate_search(
            "momentum",
            {"ema_slow": 26},
            (Axis("ema_fast", 20, 30, 1),),
            frozenset(),
            method="grid",
            budget=1,
            seed=1,
            objective=None,
        )


def test_settings_page_saves_reloads_and_keeps_execution_off() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    try:
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        cursor = session.scalar(select(CollectionJob.cursor).where(CollectionJob.id == 1))
        checkpoint_before = session.scalar(select(func.count()).select_from(StrategySignal))
        signed_out = TestClient(
            create_app(lambda: session, auth=Authenticator("s" * 40, AuthSettings()), close_sessions=False)
        )
        denied = signed_out.get("/btss/settings", follow_redirects=False)
        assert denied.status_code == 303
        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        library = client.get("/btss/settings")
        assert library.status_code == 200
        assert "UNVALIDATED" in library.text
        assert "execution_enabled stays false" in library.text
        form = client.get("/btss/settings/momentum")
        assert form.status_code == 200
        assert "Fast EMA" in form.text
        assert "Fixed rules" in form.text
        assert "accepts no parameters" not in form.text
        hold = client.get("/btss/settings/hold_tao")
        assert "This rule accepts no parameters." in hold.text
        liquidity = client.get("/btss/settings/liquidity")
        assert "Required. No default." in liquidity.text
        before_versions = session.scalar(select(func.count()).select_from(StrategyVersion))
        rejected = client.post(
            "/btss/settings/liquidity",
            data={"hypothesis": HYPOTHESIS, "origin": "HUMAN", "reviewed": "yes", "action": "save"},
        )
        assert rejected.status_code == 400
        assert session.scalar(select(func.count()).select_from(StrategyVersion)) == before_versions
        blank = client.post(
            "/btss/settings/momentum",
            data={"hypothesis": HYPOTHESIS, "origin": "HUMAN", "ema_fast": "10", "action": "save"},
        )
        assert blank.status_code == 400
        saved = client.post(
            "/btss/settings/momentum",
            data={
                "hypothesis": HYPOTHESIS,
                "origin": "HUMAN",
                "reviewed": "yes",
                "action": "save",
                "ema_fast": "10",
            },
        )
        assert saved.status_code == 200
        assert HYPOTHESIS in saved.text
        assert 'value="10"' in saved.text
        strategy = session.get(Strategy, "momentum")
        assert strategy is not None
        assert strategy.validation_status == "UNVALIDATED"
        version = session.scalars(select(StrategyVersion).where(StrategyVersion.strategy_id == "momentum")).one()
        assert version.version == "0"
        assert _resolved(session, "momentum", None) == ({}, None)
        select_configuration(session, "momentum", version.id, WHEN)
        parameters, version_id = _resolved(session, "momentum", None)
        assert version_id == version.id
        assert parameters["ema_fast"] == 10
        lifecycle_id = session.scalar(select(func.min(SubnetLifecycle.id)))
        assert lifecycle_id is not None
        run_id = _signal(session, version.id, lifecycle_id)
        assert run_id
        changed = client.post(
            "/btss/settings/momentum",
            data={"hypothesis": HYPOTHESIS, "origin": "HUMAN", "reviewed": "yes", "action": "save", "ema_fast": "8"},
        )
        assert changed.status_code == 200
        rows = list(session.scalars(select(StrategyVersion).where(StrategyVersion.strategy_id == "momentum").order_by(StrategyVersion.id)))
        assert [row.version for row in rows] == ["0", "1"]
        assert rows[1].parent_version_id == rows[0].id
        assert session.scalar(select(StrategyParameter.value_text).where(StrategyParameter.version_id == rows[0].id, StrategyParameter.name == "ema_fast")) == "10"
        same = append_configuration(session, "momentum", {"ema_fast": 8}, hypothesis=HYPOTHESIS, origin="HUMAN", saved_at=WHEN)
        assert same.id == rows[1].id
        report = learning_report(session)
        assert report["ready"] is False
        assert report["fit_refused"] is True
        assert report["observed_span_208_blocks"] == "unmeasured"
        assert report["outcome_horizon"] is None
        experiment = start_experiment(
            session,
            "momentum",
            rows[0].id,
            (Axis("ema_fast", 8, 10, 2),),
            frozenset({"ema_slow"}),
            method="grid",
            budget=2,
            seed=3,
            created_at=WHEN,
        )
        assert experiment.status == "blocked"
        assert experiment.objective is None
        candidate = record_candidate(session, rows[0].id, {"ema_fast": 9}, saved_at=WHEN)
        assert candidate.origin == "OPTIMIZER"
        assert candidate.parent_version_id == rows[0].id
        assert session.get(Strategy, "momentum").validation_status == "UNVALIDATED"
        assert load_version(session, rows[0].id).normalized.parameters["ema_fast"] == 10
        latest = session.scalar(select(func.max(Block.block_number)))
        gap = evaluate_saved(session, version.id, int(latest) + 10, int(latest) + 11, WHEN)
        assert gap.status == "gap"
        assert gap.stored == 0
        learning = client.get("/btss/learning")
        assert learning.status_code == 200
        assert "unmeasured" in learning.text
        compared = client.get("/btss/compare")
        assert "does not choose a winner" in compared.text
        assert session.scalar(select(CollectionJob.cursor).where(CollectionJob.id == 1)) == cursor
        assert session.scalar(select(func.count()).select_from(StrategySignal)) >= checkpoint_before
    finally:
        transaction.rollback()
        connection.close()
        engine.dispose()


def _signal(session: Session, version_id: int, lifecycle_id: int) -> int:
    from app.database.models.btss import StrategyRun

    run = StrategyRun(version_id=version_id, evaluated_at=WHEN, watermark_block=1, status="completed")
    session.add(run)
    session.flush()
    session.add(
        StrategySignal(
            signal_id="research-lock",
            run_id=run.id,
            version_id=version_id,
            lifecycle_id=lifecycle_id,
            netuid=1,
            action="HOLD",
            signal_score=None,
            score_is_probability=False,
            as_of_block=1,
            as_of=WHEN,
            data_quality="incomplete",
            validation_status="UNVALIDATED",
            execution_enabled=False,
            reasons=["research-lock"],
            input_version="btss-research-test",
        )
    )
    session.flush()
    return run.id


def _context(closes: tuple[int, ...], volumes: tuple[int, ...]) -> StrategyContext:
    identity = SubnetIdentity(
        lifecycle_id=1,
        netuid=1,
        mechanism=1,
        market_kind="alpha_amm",
        registered_at_block=1,
        ended_block=None,
        network="finney",
        spec_version=491,
        block_number=10,
        block_hash=None,
        event_time=WHEN,
        available_at=None,
        observed_at=WHEN,
        quality="complete",
    )
    return StrategyContext(
        identity=identity,
        market=MarketSnapshot(
            lifecycle_id=1,
            block_number=10,
            block_hash=None,
            event_time=WHEN,
            available_at=None,
            observed_at=WHEN,
            source_id="closes",
            tao_reserve_rao=10,
            alpha_reserve_rao=20,
            spot_price_rao=None,
            fee_rate=None,
            quality="incomplete",
        ),
        features=(),
        quotes=(),
        portfolio=PortfolioSnapshot(synthetic=True, observed=False, alpha_rao_by_lifecycle=None),
        as_of_block=10,
        as_of=WHEN,
        config_hash="ignored",
        input_version="v0",
        closes_rao=closes,
        volumes_rao=volumes,
        net_flow_rao=1,
        history_bars=len(closes),
        evaluation_interval="4h",
    )
