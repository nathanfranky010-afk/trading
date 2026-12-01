"""Historical jobs. Database cases roll back, except the resume test which deletes its rows."""

from __future__ import annotations

import hashlib
import json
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

from app.collectors.historical.archive import observation_from_history, run_archive
from app.collectors.historical.coverage import coverage
from app.collectors.historical.jobs import backoff_seconds, create_job
from app.collectors.historical.local_files import load_local_dataset
from app.collectors.historical.prices import store_market_chart
from app.collectors.historical.taostats import apply_taostats
from app.config.loader import project_root
from app.core.errors import ChainUnavailable, QualityError
from app.database.models import (
    Block,
    CollectionJob,
    DataQualityIssue,
    SubnetLifecycle,
    SubnetPoolSnapshot,
    TaoPriceHistory,
)

FIXTURE = project_root() / "tests" / "fixtures" / "chain" / "spec-491" / "storage_missing.json"
CHART = project_root() / "tests" / "fixtures" / "coingecko" / "market_chart.json"
WHEN = datetime(2026, 11, 19, 14, 40, tzinfo=timezone.utc)


def test_a_historical_range_fetches_one_height_unless_asked() -> None:
    from app.workers.backfill import _parser

    args = _parser().parse_args(["range", "--from", "9544050", "--to", "9549350"])
    assert args.batch == 1
    assert args.interval == 1.0


def test_backoff_grows_and_keeps_a_fixed_jitter() -> None:
    assert backoff_seconds(1, 0) == 1
    assert backoff_seconds(3, 0) == 4
    assert backoff_seconds(3, 0.5) == 6
    assert backoff_seconds(10, 0) == 60


def test_local_dataset_rejects_a_changed_file(tmp_path) -> None:
    body = tmp_path / "rows.json"
    body.write_text('{"rows": []}', encoding="utf-8")
    digest = hashlib.sha256(body.read_bytes()).hexdigest()
    manifest = {
        "schema_version": "local-dataset-v1",
        "sha256": digest,
        "start": "2026-11-19T00:00:00+00:00",
        "end": "2026-11-19T00:00:00+00:00",
        "source": "unit-fixture",
        "file": "rows.json",
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    loaded = load_local_dataset(tmp_path)
    assert loaded["sha256"] == digest
    assert loaded["body"] == {"rows": []}
    body.write_text('{"rows": [1]}', encoding="utf-8")
    with pytest.raises(QualityError, match="checksum"):
        load_local_dataset(tmp_path)


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def _prepare(url: str):
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    return create_engine(url, poolclass=NullPool)


def _reader(payload: dict):
    early = observation_from_history(payload)

    def read(height: int):
        if height == early.number:
            return early
        if height in {1001, 1002}:
            return observation_from_history(
                {
                    "block": height,
                    "hash_prefix": f"0x{height:016x}",
                    "timestamp": "2023-03-20T22:09:12+00:00",
                    "extrinsics": 1,
                }
            )
        raise ChainUnavailable(f"no fixture for {height}")

    return read


def test_archive_resume_and_unsupported_pool() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    engine = _prepare(_database_url())
    job_id = None
    try:
        with engine.begin() as connection:
            session = Session(bind=connection)
            session.add(
                SubnetLifecycle(
                    netuid=1,
                    registered_at_block=1_497_824,
                    mechanism=1,
                    market_kind="alpha_amm",
                    first_seen_block=1000,
                )
            )
            job = create_job(
                session,
                source="archive",
                kind="blocks",
                start_block=1000,
                end_block=1002,
            )
            job_id = job.id
            run_archive(session, job, _reader(payload), limit=1, now=WHEN)
            assert job.status == "paused"
            assert job.cursor == "1001"

        with engine.begin() as connection:
            session = Session(bind=connection)
            job = session.get(CollectionJob, job_id)
            run_archive(session, job, _reader(payload), now=WHEN)
            assert job.status == "completed"
            assert job.cursor == "1003"
            stored = session.get(Block, 1000)
            assert stored.block_hash == payload["hash_prefix"]
            assert stored.block_time == datetime.fromisoformat(payload["timestamp"])
            assert stored.parent_hash is None
            assert stored.spec_version is None
            assert stored.extrinsic_count == payload["extrinsics"]
            issue = session.scalars(
                select(DataQualityIssue).where(DataQualityIssue.block_number == 1000)
            ).one()
            assert issue.issue_code == "runtime_unsupported"
            assert "SubnetTAO" in issue.detail
            pools = session.scalar(
                select(func.count()).select_from(SubnetPoolSnapshot).where(
                    SubnetPoolSnapshot.block_number == 1000
                )
            )
            assert pools == 0
            spans = {row.dataset: row for row in coverage(session)}
            assert spans["blocks"].start == "1000"
            assert spans["blocks"].end == "1002"
            assert spans["subnet_pool_snapshots"].row_count == 0

            chart = json.loads(CHART.read_text(encoding="utf-8"))
            price_job = create_job(session, source="coingecko", kind="tao_usd")
            assert store_market_chart(session, price_job, chart, retrieved_at=WHEN) == 1
            point = session.scalars(select(TaoPriceHistory)).one()
            assert point.provider == "coingecko"
            assert point.observed_at == datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc)
            assert point.price_usd == Decimal("198.57")
            assert point.market_cap_usd is None
            assert point.volume_usd is None
            assert point.raw["prices"] == [1700000000000, 198.57]
            assert price_job.cursor == point.observed_at.astimezone(timezone.utc).isoformat()

            blocked = create_job(session, source="taostats", kind="external_pools", start_block=1000, end_block=1000)
            apply_taostats(session, blocked, api_key=None)
            assert blocked.status == "blocked"
            assert "TAOSTATS_API_KEY" in blocked.last_error
            assert session.scalar(select(func.count()).select_from(SubnetPoolSnapshot)) == 0
    finally:
        if job_id is not None:
            with engine.begin() as connection:
                connection.exec_driver_sql(
                    "DELETE FROM btis.data_quality_issues WHERE block_number BETWEEN 1000 AND 1002"
                )
                connection.exec_driver_sql(
                    "DELETE FROM btis.data_quality_reports WHERE job_id IN ("
                    "SELECT id FROM btis.collection_jobs "
                    "WHERE (source = 'archive' AND kind = 'blocks' AND start_block = 1000 AND end_block = 1002) "
                    "OR (source = 'coingecko' AND kind = 'tao_usd') "
                    "OR (source = 'taostats' AND kind = 'external_pools' AND start_block = 1000 AND end_block = 1000))"
                )
                connection.exec_driver_sql(
                    "DELETE FROM btis.tao_price_history WHERE provider = 'coingecko' "
                    "AND observed_at = TIMESTAMPTZ '2023-11-14 22:13:20+00'"
                )
                connection.exec_driver_sql(
                    "DELETE FROM btis.collection_checkpoints WHERE stream LIKE 'backfill_%%'"
                )
                connection.exec_driver_sql(
                    "DELETE FROM btis.subnet_pool_snapshots WHERE block_number BETWEEN 1000 AND 1002"
                )
                connection.exec_driver_sql(
                    "DELETE FROM btis.subnet_lifecycles "
                    "WHERE netuid = 1 AND registered_at_block = 1497824 AND first_seen_block = 1000"
                )
                connection.exec_driver_sql(
                    "DELETE FROM btis.blocks WHERE block_number BETWEEN 1000 AND 1002"
                )
                connection.exec_driver_sql(
                    "DELETE FROM btis.collection_jobs "
                    "WHERE (source = 'archive' AND kind = 'blocks' AND start_block = 1000 AND end_block = 1002) "
                    "OR (source = 'coingecko' AND kind = 'tao_usd') "
                    "OR (source = 'taostats' AND kind = 'external_pools' AND start_block = 1000 AND end_block = 1000)"
                )
        engine.dispose()
