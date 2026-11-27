"""A gap, a broken parent, or an unaccepted spec is not a continuous input window."""

from __future__ import annotations

import asyncio

import pytest

from app.blockchain.acceptance import decoder_accepted
from app.blockchain.adaptation import DECODER_ID, baseline_digests, load_compatible, readset_hash
from app.blockchain.runtimes import EXTRA, SPEC_NAME
from app.blockchain.spec_gate import supported_versions
from app.collectors.blocks import catchup
from app.collectors.continuity import (
    catch_up_seconds,
    inspect_blocks,
    missing_count,
    percentile,
    segment_containing,
    window_continuous,
)
from app.blockchain.rpc_pace import pace
from app.database.models import RuntimeDecoder


def _chain(*numbers: int) -> list[tuple[int, str, str | None]]:
    rows = []
    previous = None
    for number in numbers:
        digest = f"hash-{number}"
        rows.append((number, digest, previous))
        previous = digest
    return rows


def test_a_hole_is_a_gap_and_the_later_segment_stays_separate() -> None:
    found = inspect_blocks(_chain(1, 2, 5, 6))
    assert found.continuous is False
    assert [(item.first, item.last, item.count) for item in found.segments] == [(1, 2, 2), (5, 6, 2)]
    assert found.gaps[0].first_missing == 3
    assert found.gaps[0].last_missing == 4
    assert found.gaps[0].count == 2
    assert missing_count(1, 6, 4) == 2
    assert window_continuous(_chain(1, 2, 5, 6), 5, 6) is True
    assert window_continuous(_chain(1, 2, 5, 6), 1, 6) is False


def test_an_unobserved_parent_does_not_split_a_contiguous_run() -> None:
    found = inspect_blocks([(1, "a", None), (2, "b", None), (4, "c", None)])
    assert [(item.first, item.last) for item in found.segments] == [(1, 2), (4, 4)]
    assert segment_containing(found, 2).first == 1
    assert segment_containing(found, 3) is None
    assert segment_containing(found, 4).last == 4


def test_adjacent_blocks_with_a_wrong_parent_are_not_continuous() -> None:
    rows = [(1, "a", None), (2, "b", "other")]
    found = inspect_blocks(rows)
    assert found.gaps == ()
    assert found.breaks[0].block_number == 2
    assert window_continuous(rows, 1, 2) is False


def test_catch_up_time_is_withheld_when_commits_do_not_outrun_the_chain() -> None:
    assert catch_up_seconds(100, 0.2, 0.2) is None
    assert catch_up_seconds(100, 0.1, 0.2) is None
    assert catch_up_seconds(100, 0.5, 0.1) == pytest.approx(250)
    assert percentile([], 50) is None
    assert percentile([1, 2, 3, 4], 50) == 2
    assert percentile([1, 2, 3, 4], 95) == 4
    assert pace([], blocks=10, elapsed_seconds=5, retries=0) is None
    measured = pace([1, 2, 3, 4], blocks=4, elapsed_seconds=10, retries=2)
    assert measured["p50_seconds"] == 2
    assert measured["p95_seconds"] == 4
    assert measured["retries"] == 2
    assert measured["blocks_per_minute"] == pytest.approx(24)


class _Decoder:
    def __init__(self, status: str, fingerprint: str, decoder_id: str = DECODER_ID, spec_version: int = 497) -> None:
        self.status = status
        self.execution_enabled = False
        self.spec_name = SPEC_NAME
        self.decoder_id = decoder_id
        self.readset_hash = fingerprint
        self.spec_version = spec_version


class _Session:
    def __init__(self, row: _Decoder | None) -> None:
        self.row = row

    def get(self, model, key):
        if model is RuntimeDecoder and self.row is not None and key == self.row.spec_version:
            return self.row
        return None

    def scalars(self, _query):
        row = self.row

        class _Rows:
            def all(self) -> list:
                return [] if row is None else [row]

        return _Rows()


def test_a_compatible_row_is_accepted_and_a_changed_read_set_is_refused() -> None:
    fingerprint = readset_hash(baseline_digests())
    assert decoder_accepted(_Session(_Decoder("COMPATIBLE", fingerprint)), 497) is True
    assert decoder_accepted(_Session(_Decoder("COMPATIBLE", "changed-read-set")), 497) is False
    assert decoder_accepted(_Session(_Decoder("COMPATIBLE", fingerprint, decoder_id="other")), 497) is False
    assert decoder_accepted(_Session(_Decoder("INCOMPATIBLE", fingerprint)), 497) is False
    assert decoder_accepted(_Session(_Decoder("QUARANTINED", fingerprint, spec_version=498)), 498) is False
    assert decoder_accepted(_Session(None), 496) is False
    assert decoder_accepted(_Session(None), 495) is True


def test_only_a_matching_fingerprint_is_bound_into_another_process() -> None:
    fingerprint = readset_hash(baseline_digests())
    EXTRA.pop(497, None)
    try:
        assert load_compatible(_Session(_Decoder("COMPATIBLE", "changed-read-set"))) == 0
        assert 497 not in supported_versions()
        assert load_compatible(_Session(_Decoder("COMPATIBLE", fingerprint))) == 1
        assert 497 in supported_versions()
    finally:
        EXTRA.pop(497, None)


class _Store:
    def __init__(self) -> None:
        self.last = 10
        self.committed: list[int] = []


def test_a_failed_batch_retries_the_same_first_height(monkeypatch) -> None:
    store = _Store()
    calls = {"n": 0}

    class FakeSession:
        def __init__(self, engine):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def connection(self):
            return None

        def commit(self):
            return None

    async def bundle(reader, height, market):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("throttled")
        return type("Bundle", (), {"number": height})()

    def ingest(session, bundle, source):
        assert bundle.number == store.last + 1
        store.committed.append(bundle.number)
        store.last = bundle.number

    monkeypatch.setattr(catchup, "Session", FakeSession)
    monkeypatch.setattr(catchup, "checkpoint", lambda session: (store.last, "0x"))
    monkeypatch.setattr(catchup, "ingest", ingest)
    monkeypatch.setattr(catchup, "ensure_block_span", lambda conn, a, b: None)
    monkeypatch.setattr(catchup, "reader_bundle", bundle)

    class Head:
        async def finalized_height(self):
            return 12

    with pytest.raises(RuntimeError, match="throttled"):
        asyncio.run(catchup.catch_up(Head(), None, market=object(), batch=2, near_head=0))
    assert store.committed == []
    assert store.last == 10
    stored = asyncio.run(catchup.catch_up(Head(), None, market=object(), batch=2, near_head=0))
    assert stored == 2
    assert store.committed == [11, 12]


def test_a_provider_limit_retries_one_height_from_the_same_block(monkeypatch) -> None:
    from app.core.errors import ChainUnavailable

    store = _Store()
    calls = {"n": 0}

    class FakeSession:
        def __init__(self, engine):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def connection(self):
            return None

        def commit(self):
            return None

    async def bundle(reader, height, market):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ChainUnavailable("historical_work budget_exhausted")
        return type("Bundle", (), {"number": height})()

    def ingest(session, bundle, source):
        assert bundle.number == store.last + 1
        store.committed.append(bundle.number)
        store.last = bundle.number

    monkeypatch.setattr(catchup, "Session", FakeSession)
    monkeypatch.setattr(catchup, "checkpoint", lambda session: (store.last, "0x"))
    monkeypatch.setattr(catchup, "ingest", ingest)
    monkeypatch.setattr(catchup, "ensure_block_span", lambda conn, a, b: None)
    monkeypatch.setattr(catchup, "reader_bundle", bundle)
    catchup.reset_gather_batch()

    class Head:
        async def finalized_height(self):
            return 12

    try:
        with pytest.raises(ChainUnavailable, match="historical_work"):
            asyncio.run(catchup.catch_up(Head(), None, market=object(), near_head=0))
        assert store.committed == []
        assert store.last == 10
        assert catchup.gather_batch() == 1
        stored = asyncio.run(catchup.catch_up(Head(), None, market=object(), near_head=0))
        assert stored == 2
        assert store.committed == [11, 12]
    finally:
        catchup.reset_gather_batch()
