"""A compatible spec is collected by a new attempt. The first attempt is not awaited again."""

from __future__ import annotations

import asyncio

import pytest

from app.collectors.blocks import service
from app.core.errors import ChainUnavailable, RuntimeUnsupported

REFUSAL = RuntimeUnsupported("block 9587046: spec 497 has no passing parser suite; supported specs: 491, 492, 493, 494, 495")


class _Session:
    def __init__(self, _engine) -> None:
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> bool:
        return False

    def commit(self) -> None:
        self.committed = True


def _install(monkeypatch, accept) -> list:
    notes: list = []

    async def _accept(_reader, _engine, exc):
        return await accept(exc)

    monkeypatch.setattr(service, "Session", _Session)
    monkeypatch.setattr(service, "record_unsupported", lambda _session, exc, process="live": notes.append(("unsupported", str(exc))))
    monkeypatch.setattr(service, "record_retry_failure", lambda _session, exc, process="live": notes.append(("retry", type(exc).__name__, str(exc))))
    monkeypatch.setattr("app.blockchain.adaptation.maybe_accept_runtime", _accept)
    return notes


def test_an_accepted_spec_runs_a_second_attempt(monkeypatch) -> None:
    calls = {"n": 0}

    async def start():
        calls["n"] += 1
        if calls["n"] == 1:
            raise REFUSAL
        return "committed"

    async def accept(_exc):
        return True

    _install(monkeypatch, accept)
    assert asyncio.run(service._guarded(object(), start, reader=object())) == "committed"
    assert calls["n"] == 2


def test_a_refused_spec_is_not_fetched_again(monkeypatch) -> None:
    calls = {"n": 0}

    async def start():
        calls["n"] += 1
        raise REFUSAL

    async def accept(_exc):
        return False

    notes = _install(monkeypatch, accept)
    with pytest.raises(RuntimeUnsupported, match="spec 497"):
        asyncio.run(service._guarded(object(), start, reader=object()))
    assert calls["n"] == 1
    assert notes == [("unsupported", str(REFUSAL))]


def test_a_failed_retry_keeps_its_error(monkeypatch) -> None:
    calls = {"n": 0}

    async def start():
        calls["n"] += 1
        if calls["n"] == 1:
            raise REFUSAL
        raise RuntimeError("cannot reuse already awaited coroutine")

    async def accept(_exc):
        return True

    notes = _install(monkeypatch, accept)
    with pytest.raises(RuntimeError, match="cannot reuse already awaited coroutine"):
        asyncio.run(service._guarded(object(), start, reader=object()))
    assert calls["n"] == 2
    assert notes == [("retry", "RuntimeError", "cannot reuse already awaited coroutine")]


def test_a_metadata_outage_stays_retryable(monkeypatch) -> None:
    calls = {"n": 0}

    async def start():
        calls["n"] += 1
        raise REFUSAL

    async def accept(_exc):
        raise ChainUnavailable("metadata capture did not return digests")

    notes = _install(monkeypatch, accept)
    with pytest.raises(ChainUnavailable, match="metadata capture"):
        asyncio.run(service._guarded(object(), start, reader=object()))
    assert calls["n"] == 1
    assert notes == []


def test_a_health_write_failure_does_not_replace_the_retry_error(monkeypatch) -> None:
    class _Broken:
        def __init__(self, _engine) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> bool:
            return False

        def commit(self) -> None:
            raise RuntimeError("health row")

    calls = {"n": 0}

    async def start():
        calls["n"] += 1
        if calls["n"] == 1:
            raise REFUSAL
        raise RuntimeError("second attempt")

    async def accept(*_args, **_kwargs):
        return True

    monkeypatch.setattr(service, "Session", _Broken)
    monkeypatch.setattr(service, "record_retry_failure", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("app.blockchain.adaptation.maybe_accept_runtime", accept)
    with pytest.raises(RuntimeError, match="second attempt"):
        asyncio.run(service._guarded(object(), start, reader=object()))
    assert calls["n"] == 2
