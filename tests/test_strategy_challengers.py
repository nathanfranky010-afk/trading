"""An approved challenger publishes beside the selected version when the publisher opts in."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import project_root
from app.database.models import Block, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btss import StrategyReview, StrategySelection, StrategySignal
from app.database.partitions import ensure_block_span
from app.risk.decision import Policy, RiskRequest, _research_limits
from app.strategy.configuration import insert_version
from app.strategy.publish import _challengers, _evaluate_block, _publisher_settings, research_registry

WHEN = datetime(2026, 12, 15, tzinfo=timezone.utc)
BLOCK = 880_001


def _engine():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    return create_engine(url, poolclass=NullPool)


def test_yaml_enables_one_challenger() -> None:
    from pathlib import Path

    from app.config.loader import load_config

    settings = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={},
        env_file=Path("/tmp/btis-no-such-env-file"),
    ).strategy_publisher
    assert settings.challengers_enabled is True
    assert settings.max_challengers == 1


def test_challenger_env_overrides_the_yaml_default() -> None:
    from pathlib import Path

    from app.config.loader import load_config
    from app.core.errors import ConfigError

    path = project_root() / "config" / "base.yaml"
    missing = Path("/tmp/btis-no-such-env-file")
    quiet = load_config(path, require_database=False, environ={}, env_file=missing)
    assert quiet.strategy_publisher.challengers_enabled is True
    assert quiet.strategy_publisher.max_challengers == 1
    enabled = load_config(
        path,
        require_database=False,
        environ={"BTIS_STRATEGY_CHALLENGERS_ENABLED": "true", "BTIS_STRATEGY_MAX_CHALLENGERS": "2"},
        env_file=missing,
    )
    assert enabled.strategy_publisher.challengers_enabled is True
    assert enabled.strategy_publisher.max_challengers == 2
    off = load_config(
        path,
        require_database=False,
        environ={"BTIS_STRATEGY_CHALLENGERS_ENABLED": "false"},
        env_file=missing,
    )
    assert off.strategy_publisher.challengers_enabled is False
    with pytest.raises(ConfigError):
        load_config(
            path, require_database=False, environ={"BTIS_STRATEGY_MAX_CHALLENGERS": "nope"}, env_file=missing,
        )
    with pytest.raises(ConfigError):
        load_config(
            path, require_database=False, environ={"BTIS_STRATEGY_CHALLENGERS_ENABLED": "maybe"}, env_file=missing,
        )


def test_an_open_position_blocks_a_buy_from_either_version() -> None:
    policy = Policy(version="challenger-cap", max_open_positions=8, allow_scale_in=False)
    request = RiskRequest(
        signal_id="challenger-buy", signal_block=1, expires_at=None, evaluated_at=WHEN,
        strategy="mean_reversion", strategy_version="1202", lifecycle_id=1, netuid=1,
        block_number=1, spec_version=493, action="BUY", requested_rao=1, equity_rao=100,
        cash_rao=100, held_alpha_rao=0, spot_rao=1, reserve_tao_rao=1, quote_size_rao=1,
        quote_output_rao=1, open_positions=1, lifecycle_already_open=True,
    )
    assert _research_limits(policy, request) == "position_limit"


def test_an_approved_challenger_publishes_its_own_version() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection, join_transaction_mode="create_savepoint")
            ensure_block_span(connection, BLOCK, BLOCK)
            session.add(Block(
                block_number=BLOCK, block_hash="0xchallenger", block_time=WHEN, spec_version=493, source="live",
            ))
            netuid = int(session.scalar(select(func.max(SubnetLifecycle.netuid))) or 0) + 1
            lifecycle = SubnetLifecycle(
                netuid=netuid, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            session.add(SubnetPoolSnapshot(
                block_number=BLOCK, lifecycle_id=lifecycle.id,
                tao_reserve_rao=Decimal(1_000_000_000), alpha_reserve_rao=Decimal(2_000_000_000),
                spot_price_rao=Decimal(1_000_000),
            ))
            stamp = str(lifecycle.id)
            parent = insert_version(
                session, "mean_reversion", {"lookback": 30}, hypothesis="parent", origin="HUMAN",
                saved_at=WHEN, parent_version_id=None, version_label=f"27-{stamp}",
            )
            extra = insert_version(
                session, "mean_reversion", {"lookback": 4}, hypothesis="older challenger", origin="HUMAN",
                saved_at=WHEN, parent_version_id=parent.id, version_label=f"1201-{stamp}",
            )
            child = insert_version(
                session, "mean_reversion", {"lookback": 30, "stop_enabled": True}, hypothesis="stop on",
                origin="HUMAN", saved_at=WHEN, parent_version_id=parent.id, version_label=f"1202-{stamp}",
            )
            for row in (child, extra):
                session.add(StrategyReview(
                    version_id=row.id, reviewer="Nathan", status="APPROVED", evidence="challenger",
                    execution_enabled=False, reviewed_at=WHEN,
                ))
            selection = session.get(StrategySelection, "mean_reversion")
            if selection is None:
                session.add(StrategySelection(strategy_id="mean_reversion", version_id=parent.id, selected_at=WHEN))
            else:
                selection.version_id = parent.id
                selection.selected_at = WHEN
            session.flush()
            assert [item[1] for item in _challengers(session, "mean_reversion", parent.id, 1)] == [child.id]
            publisher = _publisher_settings().model_copy(update={"challengers_enabled": True, "max_challengers": 1})
            stored, rejected = _evaluate_block(
                session, research_registry(), [lifecycle], session.get(Block, BLOCK), WHEN,
                only="mean_reversion", publisher=publisher,
            )
            rows = session.scalars(select(StrategySignal).where(StrategySignal.lifecycle_id == lifecycle.id)).all()
            assert rejected == 0 and stored == 2 and len(rows) == 2
            assert {row.version_id for row in rows} == {parent.id, child.id}
            assert all(row.execution_enabled is False for row in rows)
            from pathlib import Path

            from app.config.loader import load_config

            quiet = load_config(
                project_root() / "config" / "base.yaml",
                require_database=False,
                environ={},
                env_file=Path("/tmp/btis-no-such-env-file"),
            ).strategy_publisher
            assert quiet.challengers_enabled is True
            assert quiet.max_challengers == 1
            transaction.rollback()
    finally:
        engine.dispose()
