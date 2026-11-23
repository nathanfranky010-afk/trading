"""The gapped campaign window is not authorized. No budget is stored. The write rolls back."""

import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.backtesting.research_orchestration import RULE_VERSION, record_campaign
from app.config.loader import environment_value, project_root
from app.core.errors import ConfigError
from app.database.models import CollectionJob
from app.database.models.btbs import ResearchDataset

WHEN = datetime(2026, 11, 23, 13, 56, tzinfo=timezone.utc)


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_the_gapped_campaign_is_not_authorized() -> None:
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
                    record_campaign(session, "  ", WHEN)
                row = record_campaign(session, "research-operator", WHEN)
                again = record_campaign(session, "research-operator", WHEN)
                research = session.get(ResearchDataset, row.research_dataset_id)
                job = session.get(CollectionJob, 109)
                assert again.id == row.id
                assert row.rule_version == RULE_VERSION
                assert row.state == "not_authorized" and row.authorized is False and row.started is False
                assert row.governance_present is False
                assert row.budget_trials is None and row.memory_bytes is None and row.timeout_seconds is None
                assert row.from_block == 9_541_914 and row.to_block == 9_555_569 and row.gap_blocks == 5_637
                assert research is not None and research.status == "rejected" and research.rejection == "range_not_stored"
                assert row.job_id == 109 and row.job_cursor == "9543714" and row.job_status == "paused"
                assert job is not None and job.cursor == "9543714" and job.status == "paused"
                assert "no compute budget is stored" in row.evidence and "no campaign was started" in row.evidence
                assert row.fingerprint in row.evidence and len(row.fingerprint) == 64
                assert row.execution_enabled is False and row.result_is_performance is False
                assert session.scalar(select(func.count()).select_from(CollectionJob)) == 1
                assert session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) == 0
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM btbs.research_campaigns")).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM btbs.research_datasets")).scalar_one() == 0
            job = connection.execute(text("SELECT cursor, status FROM btis.collection_jobs WHERE id = 109")).one()
            assert job.cursor == "9543714" and job.status == "paused"
            assert connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one() == "0268_research_cycle_assurance"
    finally:
        engine.dispose()
