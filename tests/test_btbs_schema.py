"""Schema btbs upgrades and downgrades on the test database. Production is not touched."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from app.config.loader import project_root

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)
STATEMENT = "Not a profitability claim. Not a production approval. Portfolio accounting stays in BTBS."


def _alembic(url: str) -> Config:
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_btbs_schema_round_trip() -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    cfg = _alembic(url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            revision = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            assert revision == "0005_btbs_schema"
            connection.rollback()
            transaction = connection.begin()
            run_id = connection.execute(
                text(
                    "INSERT INTO btbs.backtest_runs ("
                    "status, fidelity_label, started_at, config_hash, network, spec_version, "
                    "supported_parser, execution_enabled, result_is_performance, statement"
                    ") VALUES ("
                    "'planned', 'restricted-fixture-replay', :started_at, 'config', 'finney', 492, "
                    "false, false, false, :statement"
                    ") RETURNING id"
                ),
                {"started_at": WHEN, "statement": STATEMENT},
            ).scalar_one()
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO btbs.backtest_runs ("
                            "status, fidelity_label, started_at, config_hash, network, spec_version, "
                            "supported_parser, execution_enabled, result_is_performance, statement"
                            ") VALUES ("
                            "'planned', 'restricted-fixture-replay', :started_at, 'config', 'finney', 492, "
                            "true, false, false, :statement)"
                        ),
                        {"started_at": WHEN, "statement": STATEMENT},
                    )
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO btbs.backtest_runs ("
                            "status, fidelity_label, started_at, config_hash, network, "
                            "supported_parser, execution_enabled, result_is_performance, statement"
                            ") VALUES ("
                            "'planned', 'restricted-fixture-replay', :started_at, 'config', 'finney', "
                            "false, true, false, :statement)"
                        ),
                        {"started_at": WHEN, "statement": STATEMENT},
                    )
            order_id = connection.execute(
                text(
                    "INSERT INTO btbs.backtest_orders ("
                    "run_id, signal_id, as_of_block, as_of, action, requested_size_rao, status, explanation"
                    ") VALUES ("
                    ":run_id, 'sig', 10, :as_of, 'BLOCKED', NULL, 'intent', 'no_rule_configured'"
                    ") RETURNING id"
                ),
                {"run_id": run_id, "as_of": WHEN},
            ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO btbs.backtest_fills (order_id, quality) "
                    "VALUES (:order_id, 'not_observed')"
                ),
                {"order_id": order_id},
            )
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO btbs.backtest_fills (order_id, quantity_rao, quality) "
                            "VALUES (:order_id, 1, 'not_observed')"
                        ),
                        {"order_id": order_id},
                    )
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO btbs.backtest_ledger_entries "
                            "(run_id, asset, debit_rao, credit_rao) "
                            "VALUES (:run_id, 'TAO', 1, 1)"
                        ),
                        {"run_id": run_id},
                    )
            transaction.rollback()
        command.downgrade(cfg, "0004_btss_schema")
        with engine.connect() as connection:
            btbs = connection.execute(
                text("SELECT 1 FROM information_schema.schemata WHERE schema_name = 'btbs'")
            ).scalar_one_or_none()
            btss = connection.execute(
                text("SELECT 1 FROM information_schema.schemata WHERE schema_name = 'btss'")
            ).scalar_one()
        assert btbs is None
        assert btss == 1
        command.upgrade(cfg, "head")
    finally:
        engine.dispose()
