"""One rolled-back fixture crosses risk, paper, and dry-run. A stored buy stays refused."""

import os
from datetime import timedelta
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.api.btbs_read import tao_reserve
from app.config.loader import environment_value, project_root
from app.database.models import Block, CollectionCheckpoint, LiquidityEstimate, MarketRegime, SubnetCorrelation, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btps import PaperEntry
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.execution.lifecycle import Machine
from app.execution.policy import SPECS, ExecutionPolicy, ExecutionRequest
from app.execution.store import save
from app.execution.unsigned import ObservedCall, prepare
from app.paper.account import open_account, snapshot
from app.paper.signal import propose
from app.risk.decision import Policy
from app.risk.paper import PaperBook, paper
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy

WHEN_OFFSET = timedelta(minutes=5)
TAO = 1_000_000_000
SIZE = 10 * TAO + 7
OUTPUT = 1_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_a_fixture_crosses_risk_paper_and_dry_run_and_rolls_back() -> None:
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
            try:
                session = Session(bind=connection)
                client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
                stored = session.scalars(
                    select(StrategySignal).where(StrategySignal.action == "BUY", StrategySignal.validation_status == "UNVALIDATED").limit(1)
                ).first()
                assert stored is not None and stored.expires_at is None
                refused = paper(
                    session,
                    policy,
                    stored.signal_id,
                    PaperBook(stored.as_of, None, None, None, None, None, None),
                )
                assert refused.reason == "missing_expiry" and refused.execution_enabled is False
                account = open_account(session, "m10", 100 * TAO, stored.as_of)
                blocked = propose(session, policy, account.account_id, stored.signal_id, stored.as_of, SIZE, None)
                assert blocked.reason == "unvalidated" and blocked.decision is None
                assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.kind == "buy")) == 0
                lifecycle, block_number = _market(session)
                _fixture(session, lifecycle, block_number, stored.as_of)
                approved = propose(
                    session,
                    policy,
                    account.account_id,
                    "m10-valid",
                    stored.as_of,
                    SIZE,
                    (Decimal("0.01"), Decimal("-0.01")),
                )
                assert approved.decision is not None and approved.decision.verdict == "APPROVE"
                assert approved.decision.execution_enabled is False
                view = snapshot(session, account.account_id)
                assert view.tao_rao == 100 * TAO - SIZE
                assert view.alpha_rao[lifecycle.id] == OUTPUT
                dry = _dry_run(session, approved.decision, lifecycle.id, block_number, view.tao_rao)
                prepared = prepare(ExecutionPolicy(), dry, ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False))
                assert prepared.call is not None and prepared.call.scale_bytes is None and prepared.reason == "unsigned"
                machine = Machine()
                step = machine.advance(ExecutionPolicy(), dry, stored.as_of, ObservedCall(hotkey="5ObservedHotkey", limit_price_rao=5_000_000, allow_partial=False))
                assert step.order is not None and step.order.state == "DRY_RUN_COMPLETE"
                save(session, machine, stored.as_of, {dry.decision_id: dry}, {step.order.intent_id: prepared.call})
                assert "missing_expiry" in client.get("/btrs").text
                assert "APPROVE" in client.get("/btrs").text
                paper_page = client.get("/btps", params={"account": account.account_id})
                assert paper_page.status_code == 200 and "m10" in paper_page.text
                assert "Not a blockchain transaction" in paper_page.text
                dry_page = client.get("/btes", params={"order": dry.decision_id})
                assert dry_page.status_code == 200
                assert "DRY_RUN_COMPLETE" in dry_page.text and "Not a blockchain transaction" in dry_page.text
                assert "5ObservedHotkey" not in dry_page.text
                assert client.post("/btrs").status_code == 405
                assert client.post("/btps").status_code == 405
                assert client.post("/btes").status_code == 405
                assert stored.validation_status == "UNVALIDATED"
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btes.execution_orders")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btrs.risk_decisions")).scalar_one() == 0
    finally:
        engine.dispose()


def _market(session: Session) -> tuple[SubnetLifecycle, int]:
    watermark = session.get(StrategyCheckpoint, CONSUMER)
    assert watermark is not None and watermark.watermark_block is not None
    lifecycles = session.scalars(select(SubnetLifecycle).order_by(SubnetLifecycle.id).limit(2)).all()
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
    return lifecycles[0], pool.block_number


def _fixture(session: Session, lifecycle: SubnetLifecycle, block_number: int, as_of) -> None:
    other = session.scalars(select(SubnetLifecycle.id).where(SubnetLifecycle.id != lifecycle.id).limit(1)).one()
    session.add(Strategy(id="m10_probe", name="probe", status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id="m10_probe", version="0", code_hash="probe", config_hash="probe", created_at=as_of)
    session.add(version)
    session.flush()
    approve_strategy(session, version.id, "research-operator", "fixture coverage", as_of)
    run = StrategyRun(version_id=version.id, evaluated_at=as_of, watermark_block=block_number, status="completed")
    session.add(run)
    session.flush()
    session.add(
        StrategySignal(
            signal_id="m10-valid",
            run_id=run.id,
            version_id=version.id,
            lifecycle_id=lifecycle.id,
            netuid=lifecycle.netuid,
            action="BUY",
            signal_score=None,
            score_is_probability=False,
            as_of_block=block_number,
            as_of=as_of,
            expires_at=as_of + WHEN_OFFSET,
            reference_price_rao=5_000_000,
            entry_quote_rao=None,
            data_quality="fixture",
            validation_status="VALIDATED",
            execution_enabled=False,
            input_version="m10-v1",
        )
    )
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycle.id,
            block_number=block_number,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version="m10-v1",
            output_rao=OUTPUT,
            slippage_rao=0,
            stale=False,
        )
    )
    session.add(MarketRegime(scope="subnet", lifecycle_id=lifecycle.id, as_of_block=block_number, model_version="m10-v1", label="sideways"))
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
            model_version="m10-v1",
        )
    )
    session.flush()


def _dry_run(session: Session, decision, lifecycle_id: int, block_number: int, free_tao_rao: int) -> ExecutionRequest:
    block = session.get(Block, block_number)
    strategy = session.get(StrategyCheckpoint, CONSUMER)
    live = session.get(CollectionCheckpoint, "live_blocks")
    liquidity = session.get(CollectionCheckpoint, "analytics_liquidity")
    assert block is not None and strategy is not None and live is not None and liquidity is not None
    reserve = tao_reserve(session, lifecycle_id, block_number)
    assert reserve is not None and decision.permitted_rao is not None
    return ExecutionRequest(
        decision_id=decision.decision_id,
        verdict=decision.verdict,
        decision_execution_enabled=False,
        signal_id=decision.signal_id,
        signal_block=block_number,
        expires_at=session.get(StrategySignal, decision.signal_id).expires_at,
        evaluated_at=session.get(StrategySignal, decision.signal_id).as_of,
        lifecycle_id=lifecycle_id,
        signal_lifecycle_id=lifecycle_id,
        netuid=decision.netuid,
        signal_netuid=decision.netuid,
        block_number=block_number,
        block_observed=True,
        spec_version=block.spec_version,
        action="BUY",
        permitted_rao=int(decision.permitted_rao),
        requested_rao=SIZE,
        strategy_watermark=strategy.watermark_block,
        live_head=live.last_block,
        liquidity_watermark=liquidity.last_block,
        quote_block=block_number,
        quote_direction="tao_to_alpha",
        quote_size_rao=SIZE,
        quote_output_rao=OUTPUT,
        quote_slippage_rao=0,
        quote_stale=False,
        slippage_limit_rao=0,
        reserve_tao_rao=int(reserve),
        free_tao_rao=free_tao_rao,
        held_alpha_rao=None,
        inclusion_fee_rao=0,
        fee_rao=None,
        fee_rate=None,
        live_submit=False,
    )
