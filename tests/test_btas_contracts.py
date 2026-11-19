"""BTAS tables upgrade and downgrade on the test database."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from app.config.loader import load_config, project_root
from app.core.errors import ConfigError

WHEN = datetime(2026, 11, 19, 16, 0, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def _alembic(url: str) -> Config:
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_weights_that_do_not_sum_to_100_are_rejected(tmp_path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        """
chain:
  network: finney
  endpoint: wss://entrypoint-finney.opentensor.ai:443
  fallback_endpoints: []
  archive_endpoints: []
btas:
  score_weights_pct:
    capital_flow: 50
    price_momentum: 20
    whale_behavior: 15
    trading_volume: 15
    liquidity: 10
    subnet_fundamentals: 10
    market_regime: 5
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="sum to 100"):
        load_config(path, require_database=False, environ={}, env_file=tmp_path / "missing.env")


def test_btas_tables_round_trip_and_downgrade() -> None:
    url = _url()
    cfg = _alembic(url)
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as connection:
            revision = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            assert revision == "0004_btss_schema"
            lifecycle_id = connection.execute(
                text(
                    "SELECT id FROM btis.subnet_lifecycles "
                    "WHERE ended_block IS NULL AND market_kind = 'alpha_amm' "
                    "ORDER BY id LIMIT 1"
                )
            ).scalar_one_or_none()
            if lifecycle_id is None:
                lifecycle_id = connection.execute(
                    text(
                        "INSERT INTO btis.subnet_lifecycles "
                        "(netuid, registered_at_block, mechanism, market_kind, first_seen_block) "
                        "VALUES (64, 1, 1, 'alpha_amm', 1) RETURNING id"
                    )
                ).scalar_one()
            connection.execute(
                text(
                    "INSERT INTO btis.market_overviews "
                    '("window", bucket_start, as_of_block, observed, model_version) '
                    "VALUES ('5m', :bucket_start, 1, true, 'contract-v1')"
                ),
                {"bucket_start": WHEN},
            )
            connection.execute(
                text(
                    "INSERT INTO btis.opportunity_scores "
                    "(lifecycle_id, as_of_block, score_version, score, excluded_reason) "
                    "VALUES (:lifecycle_id, 1, 'unset', NULL, 'missing_factor')"
                ),
                {"lifecycle_id": lifecycle_id},
            )
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO btis.opportunity_scores "
                            "(lifecycle_id, as_of_block, score_version, score) "
                            "VALUES (:lifecycle_id, 2, 'unset', 101)"
                        ),
                        {"lifecycle_id": lifecycle_id},
                    )
            connection.execute(
                text(
                    "INSERT INTO btis.market_regimes "
                    "(scope, lifecycle_id, as_of_block, model_version, label) "
                    "VALUES ('global', NULL, 1, 'unset', 'uncertain')"
                )
            )
            with pytest.raises(IntegrityError):
                with connection.begin_nested():
                    connection.execute(
                        text(
                            "INSERT INTO btis.market_regimes "
                            "(scope, lifecycle_id, as_of_block, model_version, label) "
                            "VALUES ('global', NULL, 1, 'unset', 'uncertain')"
                        )
                    )
            stored = connection.execute(
                text("SELECT score FROM btis.opportunity_scores WHERE as_of_block = 1")
            ).scalar_one()
            assert stored is None

        command.downgrade(cfg, "0001_initial_schema")
        with engine.connect() as connection:
            gone = connection.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = 'btis' AND table_name = 'opportunity_scores'"
                )
            ).scalar_one_or_none()
            kept = connection.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = 'btis' AND table_name = 'blocks'"
                )
            ).scalar_one()
        assert gone is None
        assert kept == 1
        command.upgrade(cfg, "head")
    finally:
        engine.dispose()
