"""A stored signal is replayed into a decision. The paper path does not sign, and the rows roll back."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.config.loader import environment_value, project_root
from app.database.models import Block, LiquidityEstimate, MarketRegime, SubnetCorrelation, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btss import Strategy, StrategyRun, StrategySignal, StrategyVersion
from app.database.models.btrs import RiskDecision
from app.risk.decision import SPECS, Policy
from app.risk.paper import PaperBook, paper, paper_batch

WHEN = datetime(2026, 11, 22, 16, 0, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO + 1


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def _book(**changes) -> PaperBook:
    values = dict(
        evaluated_at=WHEN,
        requested_rao=SIZE,
        equity_rao=100 * TAO,
        cash_rao=15 * TAO,
        held_alpha_rao=None,
        peak_equity_rao=100 * TAO,
        returns=(Decimal("0.01"), Decimal("-0.01")),
    )
    values.update(changes)
    return PaperBook(**values)


def test_replay_uses_the_stored_signal_and_does_not_sign() -> None:
    source = Path("app/risk/paper.py").read_text()
    assert "bittensor" not in source
    assert "submit_" not in source
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    policy = Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"))
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
            unknown = paper(session, policy, "btrs-missing", _book())
            assert unknown.reason == "missing_signal"
            assert unknown.execution_enabled is False
            stored = session.scalars(
                select(StrategySignal).where(StrategySignal.action == "BUY", StrategySignal.expires_at.is_(None)).limit(1)
            ).first()
            assert stored is not None
            sparse = _book(requested_rao=None, equity_rao=None, cash_rao=None, peak_equity_rao=None, returns=None)
            replay = paper(session, policy, stored.signal_id, sparse)
            assert replay.reason == "missing_expiry"
            assert replay.execution_enabled is False
            assert paper(session, policy, stored.signal_id, sparse).decision_id == replay.decision_id
            _candidates(session, policy)
            assert "missing_expiry" in client.get("/btrs").text
            assert client.post("/btrs").status_code == 405
            transaction.rollback()
    finally:
        engine.dispose()


def _candidates(session: Session, policy: Policy) -> None:
    lifecycles = session.scalars(select(SubnetLifecycle.id).order_by(SubnetLifecycle.id).limit(2)).all()
    assert len(lifecycles) == 2
    pool = session.scalars(
        select(SubnetPoolSnapshot).where(
            SubnetPoolSnapshot.lifecycle_id == lifecycles[0],
            SubnetPoolSnapshot.tao_reserve_rao.is_not(None),
        ).limit(1)
    ).first()
    assert pool is not None
    block = session.get(Block, pool.block_number)
    assert block is not None and block.spec_version in SPECS
    session.add(Strategy(id="btrs_paper_probe", name="probe", status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(
        strategy_id="btrs_paper_probe",
        version="0",
        code_hash="probe",
        config_hash="probe",
        created_at=WHEN,
    )
    session.add(version)
    session.flush()
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, watermark_block=pool.block_number, status="completed")
    session.add(run)
    session.flush()
    first = _signal(version.id, run.id, lifecycles[0], pool.block_number, "btrs-paper-a", "btrs-paper-v1", "BUY")
    second = _signal(version.id, run.id, lifecycles[0], pool.block_number, "btrs-paper-b", "btrs-paper-v1b", "BUY")
    held = _signal(version.id, run.id, lifecycles[0], pool.block_number, "btrs-paper-hold", "btrs-paper-hold", "HOLD")
    session.add_all([first, second, held])
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycles[0],
            block_number=pool.block_number,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version="btrs-paper-v1",
            output_rao=1_000,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(
        MarketRegime(
            scope="subnet",
            lifecycle_id=lifecycles[0],
            as_of_block=pool.block_number,
            model_version="btrs-paper-v1",
            label="sideways",
        )
    )
    left, right = sorted(lifecycles)
    session.add(
        SubnetCorrelation(
            lifecycle_a=left,
            lifecycle_b=right,
            basis="alpha_tao",
            window="24h",
            as_of_block=pool.block_number,
            method="pearson",
            observations=30,
            coefficient=Decimal("0"),
            model_version="btrs-paper-v1",
        )
    )
    session.flush()
    book = _book()
    approved, rejected = paper_batch(session, policy, (("btrs-paper-a", book), ("btrs-paper-b", book)))
    assert approved.verdict == "APPROVE"
    assert approved.permitted_rao == SIZE
    assert approved.execution_enabled is False
    assert rejected.verdict == "REJECT"
    assert rejected.reason == "insufficient_tao"
    assert paper(session, policy, "btrs-paper-a", book).decision_id == approved.decision_id
    assert session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.signal_id == "btrs-paper-a")) == 1
    held_decision = paper(session, policy, "btrs-paper-hold", book)
    assert held_decision.reason == "unsupported_action"
    assert held_decision.execution_enabled is False
    with pytest.raises(RuntimeError):
        with session.begin_nested():
            paper(session, policy, "btrs-paper-b", book)
            raise RuntimeError("crash")
    other = Session(bind=session.connection())
    stored = other.scalar(select(RiskDecision).where(RiskDecision.decision_id == approved.decision_id))
    assert stored is not None
    assert stored.execution_enabled is False


def _signal(version_id: int, run_id: int, lifecycle_id: int, block_number: int, signal_id: str, input_version: str, action: str) -> StrategySignal:
    return StrategySignal(
        signal_id=signal_id,
        run_id=run_id,
        version_id=version_id,
        lifecycle_id=lifecycle_id,
        netuid=1,
        action=action,
        signal_score=None,
        score_is_probability=False,
        as_of_block=block_number,
        as_of=WHEN,
        expires_at=WHEN + timedelta(minutes=5),
        reference_price_rao=5_000_000,
        entry_quote_rao=None,
        data_quality="fixture",
        validation_status="UNVALIDATED",
        execution_enabled=False,
        input_version=input_version,
    )
