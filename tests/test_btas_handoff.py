"""A later score does not change an export cut off at the earlier block."""

from __future__ import annotations

import csv
import hashlib
import os
from decimal import Decimal
from types import SimpleNamespace

import pyarrow.parquet as pq
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.handoff import STATEMENT, export_scores
from app.database.models import OpportunityScore, ScoreComponent, SubnetLifecycle


def test_export_keeps_an_earlier_cutoff_when_a_later_score_exists(tmp_path) -> None:
    early = _score(1, 10, Decimal(25))
    later_score = _score(1, 11, Decimal(99))
    component = _component(1, 10, "price_momentum")
    later_component = _component(1, 11, "price_momentum")
    first = export_scores(_Fake(early, later_score, component, later_component), tmp_path / "first", 10)
    saved = (tmp_path / "first" / "opportunity_scores.csv").read_bytes()
    export_scores(_Fake(early, later_score, component, later_component), tmp_path / "second", 10)
    assert (tmp_path / "first" / "opportunity_scores.csv").read_bytes() == saved
    assert first["coverage"]["score_rows"] == 1
    assert first["coverage"]["component_rows"] == 1
    assert first["coverage"]["max_as_of_block"] == 10
    assert first["score_versions"] == ["btas-score-pctrank-v1"]
    assert first["config_version"] == "btas-handoff-v1"
    assert first["files"]["opportunity_scores"]["csv_sha256"] == hashlib.sha256(saved).hexdigest()
    again = export_scores(_Fake(early, later_score, component, later_component), tmp_path / "second", 10)
    assert again["files"]["opportunity_scores"]["csv_sha256"] == first["files"]["opportunity_scores"]["csv_sha256"]
    included = export_scores(_Fake(early, later_score, component, later_component), tmp_path / "later", 11)
    assert included["coverage"]["score_rows"] == 2
    assert included["coverage"]["component_rows"] == 2
    table = pq.read_table(tmp_path / "later" / "score_components.parquet").to_pydict()
    assert table["as_of_block"] == ["10", "11"]


def test_handoff_command_sets_the_session_read_only(tmp_path, monkeypatch) -> None:
    from app.workers import handoff

    seen: dict[str, object] = {}

    class _Connection:
        def exec_driver_sql(self, sql: str) -> None:
            seen["sql"] = sql

    class _Session:
        def connection(self) -> _Connection:
            return _Connection()

        def rollback(self) -> None:
            seen["rollback"] = True

        def __enter__(self) -> _Session:
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

    monkeypatch.setattr(handoff, "load_config", lambda *args, **kwargs: SimpleNamespace(database_url="postgresql+psycopg://u@h/btis_test", log=SimpleNamespace(level="INFO")))
    monkeypatch.setattr(handoff, "create_engine", lambda *args, **kwargs: SimpleNamespace(dispose=lambda: None))
    monkeypatch.setattr(handoff, "Session", lambda engine: _Session())
    monkeypatch.setattr(
        handoff,
        "export_scores",
        lambda session, directory, block, **kwargs: seen.update(block=block, directory=directory) or {"coverage": {"score_rows": 0}},
    )
    assert handoff.main(["--as-of-block", "10", "--output", str(tmp_path)]) == 0
    assert seen["sql"] == "SET TRANSACTION READ ONLY"
    assert seen["rollback"] is True
    assert seen["block"] == 10
    assert seen["directory"] == tmp_path


def test_future_score_leaves_the_export_unchanged(tmp_path) -> None:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            lifecycle = SubnetLifecycle(
                netuid=220,
                registered_at_block=1,
                mechanism=1,
                market_kind="alpha_amm",
                first_seen_block=1,
            )
            session.add(lifecycle)
            session.flush()
            session.add(
                OpportunityScore(
                    lifecycle_id=lifecycle.id,
                    as_of_block=10,
                    score_version="btas-score-identity-v1",
                    score=Decimal(25),
                    rank=1,
                )
            )
            session.flush()
            first = export_scores(session, tmp_path / "first", 10)
            assert first["statement"] == STATEMENT
            assert first["coverage"]["score_rows"] == 1
            assert first["coverage"]["max_as_of_block"] == 10
            saved = list(csv.DictReader((tmp_path / "first" / "opportunity_scores.csv").open()))
            assert saved == [{"lifecycle_id": str(lifecycle.id), "as_of_block": "10", "score_version": "btas-score-identity-v1", "score": "25.000000000000000000", "excluded_reason": "", "rank": "1", "coverage": ""}]
            session.add(
                OpportunityScore(
                    lifecycle_id=lifecycle.id,
                    as_of_block=11,
                    score_version="btas-score-identity-v1",
                    score=Decimal(99),
                    rank=1,
                )
            )
            session.flush()
            assert list(csv.DictReader((tmp_path / "first" / "opportunity_scores.csv").open())) == saved
            second = export_scores(session, tmp_path / "second", 10)
            assert second["files"]["opportunity_scores"]["csv_sha256"] == first["files"]["opportunity_scores"]["csv_sha256"]
            assert second["coverage"]["score_rows"] == 1
            loaded = pq.read_table(tmp_path / "second" / "opportunity_scores.parquet").to_pydict()
            assert loaded["score"] == ["25.000000000000000000"]
            assert loaded["as_of_block"] == ["10"]
            later = export_scores(session, tmp_path / "later", 11)
            assert later["coverage"]["score_rows"] == 2
            transaction.rollback()
    finally:
        engine.dispose()


def _score(lifecycle_id: int, block: int, score: Decimal) -> SimpleNamespace:
    return SimpleNamespace(
        lifecycle_id=lifecycle_id,
        as_of_block=block,
        score_version="btas-score-pctrank-v1",
        score=score,
        excluded_reason=None,
        rank=1,
        coverage=None,
    )


def _component(lifecycle_id: int, block: int, factor: str) -> SimpleNamespace:
    return SimpleNamespace(
        lifecycle_id=lifecycle_id,
        as_of_block=block,
        score_version="btas-score-pctrank-v1",
        factor=factor,
        weight_pct=20,
        factor_score=Decimal(50),
        contribution=Decimal(10),
    )


class _Rows:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return self._rows


class _Fake:
    def __init__(self, *rows: object) -> None:
        self.scores = [row for row in rows if not hasattr(row, "factor")]
        self.components = [row for row in rows if hasattr(row, "factor")]

    def scalars(self, statement: object) -> _Rows:
        entity = statement.column_descriptions[0]["entity"]
        if entity is OpportunityScore:
            return _Rows(self.scores)
        if entity is ScoreComponent:
            return _Rows(self.components)
        return _Rows([])
