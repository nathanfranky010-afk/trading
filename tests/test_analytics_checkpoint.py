"""The collector may advance live_blocks during a pass. Analytics must not."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.analytics.pipeline import INGESTION, ModuleResult, _done, run_pipeline
from app.collectors.continuity import Segment
from app.database.models import CollectionCheckpoint


class _Session:
    def __init__(self) -> None:
        self.pinned = CollectionCheckpoint(stream=INGESTION, last_block=9_605_680, last_hash="0xold", spec_version=497)
        self.advanced = CollectionCheckpoint(stream=INGESTION, last_block=9_605_920, last_hash="0xnew", spec_version=497)
        self.expunged = False
        self.committed = False
        self.identity_map = {"live_blocks": self.pinned}
        self.new: set = set()
        self.dirty: set = set()
        self.deleted: set = set()
        self.added: list = []

    def get(self, model, key):
        if getattr(model, "__name__", "") == "CollectionCheckpoint" and key == INGESTION:
            if self.expunged:
                return self.advanced
            return self.pinned
        return None

    def add(self, row) -> None:
        self.added.append(row)

    def flush(self) -> None:
        return None

    def expunge_all(self) -> None:
        self.expunged = True
        self.identity_map.clear()

    def commit(self) -> None:
        self.committed = True

    def is_modified(self, obj, include_collections: bool = False) -> bool:
        del include_collections
        return obj in self.dirty


def _settings():
    return SimpleNamespace(btas=SimpleNamespace(regime=None, correlation=None, scoring=None, indicators=None))


def test_a_collector_advance_mid_pass_still_commits(monkeypatch) -> None:
    session = _Session()

    def fake_run(session, settings, stream, segment, limit, step, moment, marker=None):
        del settings, stream, segment, step, moment, marker
        assert limit == 9_605_680
        session.expunge_all()
        return ModuleResult("analytics_trades", "up_to_date", limit, 0)

    monkeypatch.setattr("app.analytics.pipeline._run", fake_run)
    monkeypatch.setattr(
        "app.collectors.segments.segment_at",
        lambda _session, height: (Segment(1, height, height), None),
    )
    run_pipeline(session, _settings())
    assert session.get(CollectionCheckpoint, INGESTION).last_block == 9_605_920
    session.commit()
    assert session.committed is True


def test_an_analytics_write_to_the_ingestion_checkpoint_still_fails() -> None:
    session = _Session()
    session.pinned.last_block = 9_605_681
    session.dirty.add(session.pinned)
    with pytest.raises(RuntimeError, match="analytics pipeline changed the ingestion checkpoint"):
        _done(session, ModuleResult("analytics_trades", "processed", 9_605_680, 0), (9_605_680, "0xold"))
    assert session.committed is False
