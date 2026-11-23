"""The gapped regime window is rejected. No label is filled. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.regime_intelligence import RULE_VERSION, record_dataset
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models.btbs import ResearchDataset

WHEN = datetime(2026, 11, 23, 13, 32, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_gapped_regime_window_is_rejected() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                session = Session(bind=connection)
                with pytest.raises(ConfigError, match="operator"):
                    record_dataset(session, "  ", WHEN)
                row = record_dataset(session, "research-operator", WHEN)
                again = record_dataset(session, "research-operator", WHEN)
                research = session.get(ResearchDataset, row.research_dataset_id)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.status == "rejected" and row.regime_label is None and row.return_rao is None
                assert row.filled_labels == 0 and row.filled_returns == 0 and row.regime_rows == 0
                assert row.from_block == 9_541_914 and row.to_block == 9_555_569 and row.gap_blocks == 5_637
                assert research is not None and research.status == "rejected" and research.rejection == "range_not_stored"
                assert "gap of 5637 blocks" in row.evidence and row.fingerprint in row.evidence
                assert len(row.fingerprint) == 64
                assert row.execution_enabled is False and row.result_is_performance is False
                assert session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.regime_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
