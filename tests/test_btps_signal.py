"""A paper account takes a signal only through BTRS. An unvalidated signal posts no legs."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.database.models import Block, LiquidityEstimate, MarketRegime, SubnetCorrelation, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btps import PaperEntry, PaperFill, PaperOrder, PaperReservation, PaperSnapshot
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account, snapshot
from app.paper.signal import propose
from app.risk.decision import SPECS, Policy
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy

WHEN = datetime(2026, 11, 22, 17, 0, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_an_unvalidated_signal_does_not_post_and_an_approval_only_reserves() -> None:
    source = Path("app/paper/signal.py").read_text()
    assert "bittensor" not in source
    assert "submit_" not in source
    assert "sim_swap" not in source
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    policy = Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
    returns = (Decimal("0.01"), Decimal("-0.01"))
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            account = open_account(session, "probe", 100 * TAO, WHEN)
            stored = session.scalars(select(StrategySignal).where(StrategySignal.action == "BUY").limit(1)).first()
            if stored is None:
                transaction.rollback()
                pytest.skip("no stored BUY signal")
            blocked = propose(session, policy, account.account_id, stored.signal_id, WHEN, SIZE, returns)
            assert blocked.reason == "unvalidated"
            assert blocked.decision is None
            assert blocked.execution_enabled is False
            assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id)) == 1
            rejected_order = session.scalar(select(PaperOrder).where(PaperOrder.signal_id == stored.signal_id))
            assert rejected_order is not None
            assert rejected_order.status == "rejected"
            assert rejected_order.execution_enabled is False
            assert session.scalar(select(func.count()).select_from(PaperFill).where(PaperFill.order_id == rejected_order.id)) == 0
            lifecycle, pool = _pool(session)
            _signal_rows(session, lifecycle, pool.block_number)
            approved = propose(session, policy, account.account_id, "btps-valid", WHEN, SIZE, returns)
            assert approved.decision is not None
            assert approved.decision.verdict == "APPROVE"
            assert approved.reserved_rao == 0
            assert approved.policy_version == "btrs-policy-v2"
            filled = snapshot(session, account.account_id)
            assert filled.tao_rao == 90 * TAO
            assert filled.reserved_rao == 0
            assert filled.available_rao == 90 * TAO
            assert filled.alpha_rao == {lifecycle.id: 1_000}
            filled_order = session.scalar(select(PaperOrder).where(PaperOrder.signal_id == "btps-valid"))
            assert filled_order is not None and filled_order.status == "filled"
            quote_fill = session.scalar(select(PaperFill).where(PaperFill.order_id == filled_order.id))
            assert quote_fill is not None
            assert int(quote_fill.output_rao) == 1_000
            assert quote_fill.fee_rao is None
            assert quote_fill.execution_enabled is False
            shot = session.scalars(select(PaperSnapshot).where(PaperSnapshot.account_id == account.account_id).order_by(PaperSnapshot.id.desc())).first()
            assert shot is not None and int(shot.cash_tao_rao) == 90 * TAO
            again = propose(session, policy, account.account_id, "btps-valid", WHEN, SIZE, returns)
            assert again.decision is not None
            assert again.decision.decision_id == approved.decision.decision_id
            assert snapshot(session, account.account_id).tao_rao == 90 * TAO
            assert session.scalar(select(func.count()).select_from(PaperFill).where(PaperFill.order_id == filled_order.id)) == 1
            rejected = propose(session, policy, account.account_id, "btps-second", WHEN, 95 * TAO, returns)
            assert rejected.decision is not None
            assert rejected.decision.reason == "insufficient_tao"
            assert rejected.reserved_rao == 0
            assert session.scalar(select(func.count()).select_from(PaperReservation).where(PaperReservation.released_at.is_(None))) == 0
            assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id, PaperEntry.kind == "buy")) == 1
            late = propose(session, policy, account.account_id, "btps-late", WHEN + timedelta(minutes=5), SIZE, returns)
            assert late.reason == "stale"
            assert snapshot(session, account.account_id).tao_rao == 90 * TAO
            mismatch = propose(session, policy, account.account_id, "btps-netuid", WHEN, SIZE, returns)
            assert mismatch.reason == "subnet_mismatch"
            assert session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.signal_id == "btps-netuid")) == 0
            transaction.rollback()
    finally:
        engine.dispose()


def _pool(session: Session) -> tuple[SubnetLifecycle, SubnetPoolSnapshot]:
    watermark = session.get(StrategyCheckpoint, CONSUMER)
    assert watermark is not None and watermark.watermark_block is not None
    lifecycles = session.scalars(select(SubnetLifecycle).order_by(SubnetLifecycle.id).limit(2)).all()
    assert len(lifecycles) == 2
    pool = session.scalars(
        select(SubnetPoolSnapshot).where(
            SubnetPoolSnapshot.lifecycle_id == lifecycles[0].id,
            SubnetPoolSnapshot.block_number <= watermark.watermark_block,
            SubnetPoolSnapshot.tao_reserve_rao.is_not(None),
        ).limit(1)
    ).first()
    assert pool is not None
    block = session.get(Block, pool.block_number)
    assert block is not None and block.spec_version in SPECS
    return lifecycles[0], pool


def _signal_rows(session: Session, lifecycle: SubnetLifecycle, block_number: int) -> None:
    other = session.scalars(select(SubnetLifecycle.id).where(SubnetLifecycle.id != lifecycle.id).limit(1)).one()
    session.add(Strategy(id="btps_probe", name="probe", status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id="btps_probe", version="0", code_hash="probe", config_hash="probe", created_at=WHEN)
    session.add(version)
    session.flush()
    approve_strategy(session, version.id, "research-operator", "fixture coverage", WHEN)
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=block_number, status="completed")
    session.add(run)
    session.flush()
    expires = WHEN + timedelta(minutes=5)
    common = dict(
        run_id=run.id,
        version_id=version.id,
        lifecycle_id=lifecycle.id,
        action="BUY",
        signal_score=None,
        score_is_probability=False,
        as_of_block=block_number,
        as_of=WHEN,
        expires_at=expires,
        reference_price_rao=5_000_000,
        entry_quote_rao=None,
        data_quality="fixture",
        validation_status="VALIDATED",
        execution_enabled=False,
    )
    session.add(StrategySignal(signal_id="btps-valid", netuid=lifecycle.netuid, input_version="btps-v1", **common))
    session.add(StrategySignal(signal_id="btps-second", netuid=lifecycle.netuid, input_version="btps-v1b", **common))
    session.add(StrategySignal(signal_id="btps-late", netuid=lifecycle.netuid, input_version="btps-v1d", **common))
    session.add(StrategySignal(signal_id="btps-netuid", netuid=lifecycle.netuid + 1, input_version="btps-v1c", **common))
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycle.id,
            block_number=block_number,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version="btps-v1",
            output_rao=1_000,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(
        MarketRegime(scope="subnet", lifecycle_id=lifecycle.id, as_of_block=block_number, model_version="btps-v1", label="sideways")
    )
    left, right = sorted((lifecycle.id, other))
    session.add(
        SubnetCorrelation(
            lifecycle_a=left,
            lifecycle_b=right,
            basis="alpha_tao",
            window="24h",
            as_of_block=block_number,
            method="pearson",
            observations=30,
            coefficient=Decimal("0"),
            model_version="btps-v1",
        )
    )
    session.flush()
