"""Paper quotes the pending buy size, reads those quotes together, and retries a bar with none."""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest

from app.backtesting.execution.runtime_quote import QuoteRequest
from app.config.loader import load_config, project_root
from app.core.errors import ConfigError, ParseError
from app.database.models.base import RAO_PER_TAO
from app.paper.quotes import buy_needs_quote, fetch_then_store, gather_quotes, needed_buy_quotes, needed_exit_quotes

SIZE = RAO_PER_TAO


def _signal(**kwargs):
    base = {"action": "BUY", "lifecycle_id": 4, "netuid": 8, "as_of_block": 20}
    base.update(kwargs)
    return SimpleNamespace(**base)


def _request(size: int = 1) -> QuoteRequest:
    return QuoteRequest(4, 8, 20, "tao_to_alpha", size)


def test_pending_buys_are_quoted_at_the_order_size_only() -> None:
    buy = _signal()
    other = _signal(lifecycle_id=5, netuid=9, as_of_block=21)
    sell = _signal(action="SELL", lifecycle_id=6, netuid=10, as_of_block=22)
    plan = needed_buy_quotes([buy, other, sell], SIZE, set())
    assert len(plan) == 2
    assert {item.size_rao for item in plan} == {SIZE}
    assert {item.direction for item in plan} == {"tao_to_alpha"}
    assert {item.block_number for item in plan} == {20, 21}
    held = needed_buy_quotes([buy, other], SIZE, {(4, 20, "tao_to_alpha", SIZE)})
    assert [item.lifecycle_id for item in held] == [5]


def test_a_sell_is_quoted_at_the_held_alpha_and_a_reduce_at_the_tao_worth() -> None:
    price = 5_000_000
    held_sell = 150 * SIZE
    held_reduce = 500 * SIZE
    sell = _signal(action="SELL", lifecycle_id=6, netuid=39, as_of_block=22, reference_price_rao=price)
    reduce = _signal(action="REDUCE", lifecycle_id=7, netuid=44, as_of_block=23, reference_price_rao=price)
    buy = _signal()
    plan = needed_exit_quotes([sell, reduce, buy], SIZE, {6: held_sell, 7: held_reduce}, set())
    reduce_alpha = (SIZE * SIZE) // price
    assert [(item.lifecycle_id, item.block_number, item.direction, item.size_rao, item.netuid) for item in plan] == [
        (6, 22, "alpha_to_tao", held_sell, 39),
        (7, 23, "alpha_to_tao", reduce_alpha, 44),
    ]
    stored = needed_exit_quotes([sell], SIZE * 4, {6: held_sell}, {(6, 22, "alpha_to_tao", held_sell)})
    assert stored == []
    assert needed_exit_quotes([sell], SIZE, {6: 0}, set()) == []
    bare = _signal(action="REDUCE", lifecycle_id=8, netuid=51, as_of_block=24)
    assert needed_exit_quotes([bare], SIZE, {8: held_reduce}, set()) == []
    small = _signal(action="REDUCE", lifecycle_id=9, netuid=52, as_of_block=25, reference_price_rao=price)
    capped = needed_exit_quotes([small], SIZE, {9: reduce_alpha // 2}, set())
    assert [item.size_rao for item in capped] == [reduce_alpha // 2]


def test_a_buy_without_a_quote_waits_and_a_stored_quote_does_not() -> None:
    stored = {(4, 20, "tao_to_alpha", SIZE)}
    assert buy_needs_quote("BUY", 4, 20, SIZE, set()) is True
    assert buy_needs_quote("BUY", 4, 20, SIZE, stored) is False
    assert buy_needs_quote("SELL", 4, 20, SIZE, set()) is False
    assert buy_needs_quote("BUY", 4, 9674499, SIZE, set()) is True


def test_the_chain_fetch_runs_after_the_plan_session_closes() -> None:
    state = {"open": True}
    request = _request()

    def load():
        plan = [request]
        state["open"] = False
        return plan

    def fetch(plan):
        assert state["open"] is False
        return {item: object() for item in plan}

    def store(results) -> int:
        assert state["open"] is False
        return len(results)

    stored, failed = fetch_then_store(load(), fetch, store)
    assert stored == 1
    assert failed == 0
    stored, failed = fetch_then_store([], fetch, store)
    assert (stored, failed) == (0, 0)


def test_quotes_run_together_and_a_rate_limit_is_retried() -> None:
    async def one(_request):
        await asyncio.sleep(0.05)
        return 1

    requests = [QuoteRequest(index, index, 30, "tao_to_alpha", SIZE) for index in range(8)]
    started = time.perf_counter()
    serial = asyncio.run(
        gather_quotes(requests, one, concurrency=1, attempts=1, backoff=0, backoff_cap=0, sleep=asyncio.sleep)
    )
    serial_s = time.perf_counter() - started
    started = time.perf_counter()
    parallel = asyncio.run(
        gather_quotes(requests, one, concurrency=8, attempts=1, backoff=0, backoff_cap=0, sleep=asyncio.sleep)
    )
    parallel_s = time.perf_counter() - started
    assert len(serial) == len(parallel) == 8
    assert parallel_s < serial_s / 3

    calls = {"n": 0}
    slept: list[float] = []

    async def flaky(_request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("historical_references")
        return 7

    async def record(seconds: float) -> None:
        slept.append(seconds)

    request = _request()
    result = asyncio.run(
        gather_quotes([request], flaky, concurrency=8, attempts=3, backoff=0.5, backoff_cap=8, sleep=record)
    )
    assert result[request] == 7
    assert slept == [0.5]
    assert calls["n"] == 2


def test_a_permanent_quote_error_is_not_retried() -> None:
    calls = {"n": 0}

    async def broken(_request):
        calls["n"] += 1
        raise ParseError("swap quote is missing an integer field")

    request = _request()
    result = asyncio.run(
        gather_quotes([request], broken, concurrency=4, attempts=3, backoff=1, backoff_cap=8, sleep=asyncio.sleep)
    )
    assert result[request] is None
    assert calls["n"] == 1


def test_quote_concurrency_defaults_to_eight_and_is_configurable(tmp_path) -> None:
    settings = load_config(project_root() / "config" / "base.yaml", require_database=False, environ={}, env_file=tmp_path / "missing")
    assert settings.paper.quotes.concurrency == 8
    assert settings.paper.quotes.attempts == 3
    assert settings.btbs.quote_concurrency == 1
    changed = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_PAPER_QUOTE_CONCURRENCY": "16"},
        env_file=tmp_path / "missing",
    )
    assert changed.paper.quotes.concurrency == 16
    with pytest.raises(ConfigError):
        load_config(
            project_root() / "config" / "base.yaml",
            require_database=False,
            environ={"BTIS_PAPER_QUOTE_CONCURRENCY": "nope"},
            env_file=tmp_path / "missing",
        )
