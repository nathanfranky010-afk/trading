"""Paper trading stays simulated. An unsupported spec and a rolled-back write leave no fill."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import Block, LiquidityEstimate, MarketRegime, SubnetCorrelation, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btps import PaperEntry, PaperFill, PaperOrder
from app.database.models.btss import Strategy, StrategyCheckpoint, StrategyRun, StrategySignal, StrategyVersion
from app.paper.account import open_account, snapshot
from app.paper.signal import propose
from app.paper.worker import arm, emergency_stop, run_once
from app.risk.decision import Policy
from app.strategy.registry import CONSUMER
from app.strategy.validation import approve_strategy

WHEN = datetime(2026, 11, 22, 18, 30, tzinfo=timezone.utc)
TAO = 1_000_000_000
SIZE = 10 * TAO + 7
FEE = 123
OUTPUT = 1_000
SLIPPAGE = 50


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_paper_code_cannot_sign_or_submit() -> None:
    root = Path("app")
    files = list((root / "paper").glob("*.py")) + [root / "workers" / "paper.py", root / "api" / "btps_page.py"]
    source = "\n".join(path.read_text() for path in files)
    for banned in ("bittensor", "submit_", "sign_", "sim_swap", "extrinsic"):
        assert banned not in source
    app = Path("app/api/app.py").read_text()
    assert '@app.post("/btps"' not in app
    with pytest.raises(ConfigError, match="_test"):
        from app.paper.worker import require_test_database

        require_test_database("postgresql://u@127.0.0.1/btis")


def test_a_quote_fill_keeps_the_stored_output_and_a_rollback_removes_it() -> None:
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
            account = open_account(session, "regression", 100 * TAO, WHEN)
            lifecycle, block_number = _market(session)
            _quote(session, lifecycle, block_number)
            first = propose(session, policy, account.account_id, "btps-reg", WHEN, SIZE, returns)
            assert first.decision is not None and first.decision.verdict == "APPROVE"
            view = snapshot(session, account.account_id)
            assert view.tao_rao == 100 * TAO - SIZE
            assert view.alpha_rao[lifecycle.id] == OUTPUT
            fill = session.scalars(select(PaperFill).join(PaperOrder).where(PaperOrder.signal_id == "btps-reg")).one()
            assert int(fill.size_rao) == SIZE
            assert int(fill.output_rao) == OUTPUT
            assert int(fill.fee_rao) == FEE
            again = propose(session, policy, account.account_id, "btps-reg", WHEN, SIZE, returns)
            assert again.decision is not None and again.decision.decision_id == first.decision.decision_id
            assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id, PaperEntry.kind == "buy")) == 1
            late = propose(session, policy, account.account_id, "btps-reg-late", WHEN + timedelta(minutes=5), SIZE, returns)
            assert late.reason == "stale"
            unsupported = propose(session, policy, account.account_id, "btps-reg-spec", WHEN, SIZE, returns)
            assert unsupported.decision is not None and unsupported.decision.reason == "unsupported_spec"
            assert session.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.account_id == account.account_id, PaperEntry.kind == "buy")) == 1
            arm(session, account.account_id, SIZE, Decimal("0.01"), Decimal("0.05"), WHEN)
            emergency_stop(session, account.account_id, WHEN)
            stopped = run_once(session, account.account_id, limit=1)
            assert stopped.status == "stopped" and stopped.processed == 0
            transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btps.paper_orders")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btps.paper_accounts")).scalar_one() == 0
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
    return lifecycles[0], pool.block_number


def _quote(session: Session, lifecycle: SubnetLifecycle, block_number: int) -> None:
    other = session.scalars(select(SubnetLifecycle.id).where(SubnetLifecycle.id != lifecycle.id).limit(1)).one()
    session.add(Strategy(id="btps_reg", name="probe", status="RESEARCH", validation_status="UNVALIDATED"))
    session.flush()
    version = StrategyVersion(strategy_id="btps_reg", version="0", code_hash="probe", config_hash="probe", created_at=WHEN)
    session.add(version)
    session.flush()
    approve_strategy(session, version.id, "research-operator", "fixture coverage", WHEN)
    run = StrategyRun(version_id=version.id, evaluated_at=WHEN, status="completed")
    session.add(run)
    session.flush()
    minimum = session.scalar(select(func.min(Block.block_number)))
    assert minimum is not None and minimum > 1
    unsupported_block = minimum - 1
    session.add(
        Block(
            block_number=unsupported_block,
            block_hash="btps-spec-494",
            block_time=WHEN,
            spec_version=496,
            source="backfill",
        )
    )
    common = dict(
        run_id=run.id,
        version_id=version.id,
        lifecycle_id=lifecycle.id,
        netuid=lifecycle.netuid,
        action="BUY",
        signal_score=None,
        score_is_probability=False,
        as_of=WHEN,
        expires_at=WHEN + timedelta(minutes=5),
        reference_price_rao=5_000_000,
        entry_quote_rao=None,
        data_quality="fixture",
        validation_status="VALIDATED",
        execution_enabled=False,
    )
    session.add(StrategySignal(signal_id="btps-reg", as_of_block=block_number, input_version="btps-reg", **common))
    session.add(StrategySignal(signal_id="btps-reg-late", as_of_block=block_number, input_version="btps-reg-late", **common))
    session.add(StrategySignal(signal_id="btps-reg-spec", as_of_block=unsupported_block, input_version="btps-reg-spec", **common))
    session.add(
        LiquidityEstimate(
            lifecycle_id=lifecycle.id,
            block_number=block_number,
            direction="tao_to_alpha",
            size_rao=SIZE,
            model_version="btps-reg",
            output_rao=OUTPUT,
            fee_rao=FEE,
            slippage_rao=SLIPPAGE,
            stale=False,
        )
    )
    session.add(MarketRegime(scope="subnet", lifecycle_id=lifecycle.id, as_of_block=block_number, model_version="btps-reg", label="sideways"))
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
            model_version="btps-reg",
        )
    )
    session.flush()
