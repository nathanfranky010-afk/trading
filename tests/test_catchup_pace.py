"""Catch-up keeps block order, leaves no gap, and waits on an archive limit without reconnecting."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

from app.blockchain.parse import RuntimeLabel
from app.blockchain.runtimes import EXTRA, bind_compatible
from app.collectors.blocks import catchup
from app.collectors.blocks.service import assemble
from app.core.errors import ChainUnavailable, RuntimeUnsupported


class _Store:
    def __init__(self, last: int) -> None:
        self.last = last
        self.committed: list[int] = []


class _Session:
    def __init__(self, engine) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def connection(self):
        return None

    def commit(self) -> None:
        return None


class _Head:
    def __init__(self, head: int) -> None:
        self.head = head

    async def finalized_height(self) -> int:
        return self.head


def _patch(monkeypatch, store: _Store, bundle) -> None:
    def ingest(session, item, source):
        assert item.number == store.last + 1
        store.committed.append(item.number)
        store.last = item.number

    monkeypatch.setattr(catchup, "Session", _Session)
    monkeypatch.setattr(catchup, "checkpoint", lambda session: (store.last, "0x"))
    monkeypatch.setattr(catchup, "ingest", ingest)
    monkeypatch.setattr(catchup, "ensure_block_span", lambda conn, start, end: None)
    monkeypatch.setattr(catchup, "reader_bundle", bundle)


def _bundle(height: int, spec: int = 495):
    return type("Bundle", (), {"number": height, "spec_version": spec})()


def test_later_reads_still_commit_in_height_order(monkeypatch) -> None:
    store = _Store(10)
    finished: list[int] = []

    async def bundle(reader, height, market):
        if height == 12:
            await asyncio.sleep(0)
        else:
            await asyncio.sleep(0.02)
        finished.append(height)
        return _bundle(height)

    _patch(monkeypatch, store, bundle)
    stored = asyncio.run(catchup.catch_up(_Head(12), None, market=object(), batch=2, near_head=0, interval=0))
    assert finished[0] == 12
    assert stored == 2
    assert store.committed == [11, 12]


def test_a_limit_commits_the_prefix_and_retries_the_tail_without_a_gap(monkeypatch) -> None:
    store = _Store(10)
    attempts = {"12": 0}
    slept: list[float] = []
    concurrency: list[int] = []

    async def bundle(reader, height, market):
        if height == 12:
            attempts["12"] += 1
            if attempts["12"] == 1:
                concurrency.append(catchup.gather_batch())
                raise ChainUnavailable("historical_references budget_exhausted")
        return _bundle(height)

    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        concurrency.append(catchup.gather_batch())

    _patch(monkeypatch, store, bundle)
    catchup.reset_gather_batch()
    try:
        stored = asyncio.run(
            catchup.catch_up(
                _Head(13),
                None,
                market=object(),
                batch=3,
                near_head=0,
                limit_backoff=2,
                limit_backoff_cap=8,
                sleep=sleep,
            )
        )
    finally:
        catchup.reset_gather_batch()
    assert stored == 3
    assert store.committed == [11, 12, 13]
    assert attempts["12"] == 2
    assert slept == [2]
    assert concurrency[-1] == 1


def test_a_connection_loss_keeps_the_committed_prefix_and_still_raises(monkeypatch) -> None:
    store = _Store(10)

    async def bundle(reader, height, market):
        if height == 12:
            raise ChainUnavailable("websocket closed")
        return _bundle(height)

    _patch(monkeypatch, store, bundle)
    with pytest.raises(ChainUnavailable, match="websocket closed"):
        asyncio.run(catchup.catch_up(_Head(13), None, market=object(), batch=3, near_head=0))
    assert store.committed == [11]


def test_request_spacing_is_at_least_the_configured_interval(monkeypatch) -> None:
    store = _Store(10)
    starts: list[float] = []

    async def bundle(reader, height, market):
        starts.append(asyncio.get_running_loop().time())
        return _bundle(height)

    async def sleep(seconds: float) -> None:
        await asyncio.sleep(seconds)

    _patch(monkeypatch, store, bundle)
    asyncio.run(
        catchup.catch_up(
            _Head(12),
            None,
            market=object(),
            batch=2,
            near_head=0,
            interval=0.05,
            sleep=sleep,
        )
    )
    assert store.committed == [11, 12]
    assert starts[1] - starts[0] >= 0.05


def test_spec_497_assembles_when_a_compatible_decoder_is_bound() -> None:
    EXTRA.pop(497, None)
    with pytest.raises(RuntimeUnsupported, match="497"):
        asyncio.run(_assemble(497))
    bind_compatible(497)
    try:
        bundle = asyncio.run(_assemble(497))
    finally:
        EXTRA.pop(497, None)
    assert bundle.spec_version == 497
    assert bundle.number == 9_595_205
    assert bundle.pools == []


async def _assemble(spec: int):
    class Reader:
        async def executing_spec(self, height: int) -> RuntimeLabel:
            return RuntimeLabel(spec, "node-subtensor")

        async def block(self, height: int) -> dict:
            return {
                "number": height,
                "hash": "0xabc",
                "parentHash": "0xdef",
                "timestamp_ms": int(datetime(2026, 11, 27, tzinfo=timezone.utc).timestamp() * 1000),
                "extrinsics": [],
            }

        async def events(self, height: int) -> list:
            return []

    class Market:
        async def dynamic_info_all(self, height: int) -> list:
            return []

        async def alpha_prices_rao(self, height: int) -> dict:
            return {}

        async def fee_rates(self, netuids: list, height: int, spec_version: int) -> dict:
            return {}

    from app.collectors.blocks.loop import Header

    return await assemble(Reader(), Header(9_595_205, "0xdef", "0xabc"), Market())
