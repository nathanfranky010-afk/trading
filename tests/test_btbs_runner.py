"""BTBS runs on synthetic stored blocks inside a rolled-back btis_test transaction. Quotes come from a fake fetcher."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.liquidity import RuntimeQuote
from app.api.app import create_app
from app.backtesting.execution.runtime_quote import QuoteRequest
from app.backtesting.runner import DuplicateRun, StoredDecision, prepare, quotes_for, simulate
from app.backtesting.warehouse import RunSpec
from app.config.loader import load_config, project_root
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, LiquidityEstimate, SubnetLifecycle, SubnetPoolSnapshot
from app.database.models.btbs import (
    BacktestEquityPoint,
    BacktestFill,
    BacktestLedgerEntry,
    BacktestMetric,
    BacktestOrder,
    BacktestPosition,
    BacktestRun,
    BacktestWarning,
)
from app.database.partitions import ensure_block_span
from app.workers.backtest import run_backtest

from isolation import hide_committed

BASE = 73_000_000
START = datetime(2026, 11, 22, tzinfo=timezone.utc)
STEP = timedelta(seconds=60)
LAST = 30
STORED = 36
NETUID = 961
TAO = 1_000_000_000
NOW = datetime(2026, 11, 23, tzinfo=timezone.utc)


def _settings():
    return load_config(require_database=False, environ={}, env_file=project_root() / "missing.env")


def _open():
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    engine = create_engine(url, poolclass=NullPool)
    connection = engine.connect()
    transaction = connection.begin()
    hide_committed(connection, simulations=True)
    # run_backtest commits and rolls back; savepoints keep that inside the test transaction.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    return engine, connection, transaction, session


def _close(engine, connection, transaction, session) -> None:
    session.close()
    transaction.rollback()
    connection.close()
    engine.dispose()


def _hash(index: int) -> str:
    return f"0x{index + 9_000:064x}"


def _spot(index: int) -> int:
    return 5_000_000 + 10_000 * index


def _store(session: Session) -> SubnetLifecycle:
    ensure_block_span(session.connection(), BASE, BASE + STORED + 5)
    for index in range(STORED):
        session.add(
            Block(
                block_number=BASE + index,
                block_hash=_hash(index),
                parent_hash=_hash(index - 1),
                block_time=START + index * STEP,
                spec_version=492,
                source="live",
            )
        )
    session.flush()
    lifecycle = SubnetLifecycle(netuid=NETUID, registered_at_block=1, mechanism=1, market_kind="alpha_amm", first_seen_block=BASE)
    session.add(lifecycle)
    session.flush()
    for index in range(STORED):
        session.add(
            SubnetPoolSnapshot(
                block_number=BASE + index,
                lifecycle_id=lifecycle.id,
                tao_reserve_rao=Decimal(10_000 * TAO),
                alpha_reserve_rao=Decimal(2_000_000 * TAO),
                tao_in_emission_rao=Decimal(10),
                alpha_in_emission_rao=Decimal(20),
                alpha_out_emission_rao=Decimal(30),
                spot_price_rao=Decimal(_spot(index)),
                fee_rate=33,
            )
        )
    checkpoint = CollectionCheckpoint(stream="live_blocks", last_block=BASE + STORED - 1, last_hash=_hash(STORED - 1), spec_version=492)
    session.add(checkpoint)
    session.commit()
    return lifecycle


def _spec(**changes) -> RunSpec:
    spec = RunSpec("buy_and_hold", {}, (NETUID,), BASE, BASE + LAST, 100 * TAO, 10 * TAO)
    return replace(spec, **changes)


class Fetcher:
    """Deterministic quotes with the runtime's fee identity and a small slippage."""

    def __init__(self, *, fee_offset: int = 0, missing: bool = False, error: bool = False) -> None:
        self.calls: list[list[QuoteRequest]] = []
        self.fee_offset = fee_offset
        self.missing = missing
        self.error = error

    def __call__(self, requests: list[QuoteRequest]) -> dict[QuoteRequest, RuntimeQuote | None]:
        self.calls.append(list(requests))
        if self.error:
            raise ConnectionError("archive endpoint refused")
        out: dict[QuoteRequest, RuntimeQuote | None] = {}
        for request in requests:
            if self.missing:
                out[request] = None
                continue
            spot = _spot(request.block_number - BASE)
            fee = request.size_rao * 33 // 65535 + self.fee_offset
            if request.direction == "tao_to_alpha":
                output = (request.size_rao - fee) * TAO // spot * 999 // 1000
            else:
                output = (request.size_rao - fee) * spot // TAO * 999 // 1000
            out[request] = RuntimeQuote(output, fee, 1_000)
        return out


def _rows(session: Session, model, run_id: int) -> list:
    return list(session.scalars(select(model).where(model.run_id == run_id).order_by(model.id)))


def _fills(session: Session, run_id: int) -> list[tuple[BacktestOrder, BacktestFill]]:
    orders = _rows(session, BacktestOrder, run_id)
    out = []
    for order in orders:
        for fill in session.scalars(select(BacktestFill).where(BacktestFill.order_id == order.id)):
            out.append((order, fill))
    return out


def test_completed_run_persists_reconciles_and_renders() -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        fetch = Fetcher()
        run = run_backtest(session, _settings(), _spec(), fetch, now=NOW, commit="abc")
        assert run.status == "completed", run.error
        assert run.execution_enabled is False
        assert run.fidelity_label == "quoted-warehouse-replay"
        assert run.execution_model == "runtime-quote-v1"
        assert len(fetch.calls) == 2
        assert [request.direction for call in fetch.calls for request in call] == ["tao_to_alpha", "alpha_to_tao"]

        fills = _fills(session, run.id)
        assert [(order.action, order.status, order.explanation) for order, _fill in fills] == [
            ("BUY", "filled", "buy_and_hold"),
            ("SELL", "filled", "end_of_run"),
        ]
        (buy_order, buy), (sell_order, sell) = fills
        assert buy_order.as_of_block == BASE + 5
        assert sell_order.as_of_block == BASE + LAST
        assert buy.quality == "runtime_quote" and sell.quality == "runtime_quote"
        assert int(buy.tao_rao) == 10 * TAO
        assert int(buy.fee_rao) == 10 * TAO * 33 // 65535
        assert int(sell.fee_rao) == int(sell.quote_size_rao) * 33 // 65535
        assert int(buy.price_rao) == (int(buy.tao_rao) - int(buy.fee_rao)) * TAO // int(buy.quantity_rao)
        assert int(sell.price_rao) == int(sell.tao_rao) * TAO // int(sell.quote_size_rao)
        assert int(sell.quote_size_rao) == int(buy.quantity_rao)
        stored = session.scalars(select(func.count()).select_from(LiquidityEstimate).where(LiquidityEstimate.model_version == "btas-liquidity-v1")).one()
        assert stored == 2

        final = 100 * TAO - 10 * TAO + int(sell.tao_rao)
        assert int(run.final_value_rao) == final
        assert int(run.net_pnl_rao) == final - 100 * TAO
        assert run.total_return == Decimal(final - 100 * TAO) / Decimal(100 * TAO)

        legs = _rows(session, BacktestLedgerEntry, run.id)
        cash = sum(int(leg.credit_rao or 0) - int(leg.debit_rao or 0) for leg in legs if leg.asset == "TAO")
        alpha = sum(int(leg.credit_rao or 0) - int(leg.debit_rao or 0) for leg in legs if leg.asset.startswith("ALPHA:"))
        assert cash == final
        assert alpha == 0
        positions = _rows(session, BacktestPosition, run.id)
        assert [int(row.quantity_rao) for row in positions] == [0]
        assert int(positions[0].realized_pnl_rao) == final - 100 * TAO

        points = _rows(session, BacktestEquityPoint, run.id)
        assert int(points[0].tao_equity_rao) == 100 * TAO
        assert int(points[-1].tao_equity_rao) == final
        assert int(points[-1].cash_tao_rao) == final
        assert all(point.usd_equity is None for point in points)

        metrics = {row.name: row for row in _rows(session, BacktestMetric, run.id)}
        assert int(metrics["net_pnl_tao_rao"].value) == final - 100 * TAO
        assert metrics["sharpe"].value is None and metrics["sharpe"].applicable is False
        sell_fee = int(sell.fee_rao) * int(sell.spot_rao) // TAO
        assert int(metrics["fees_tao_rao"].value) == int(buy.fee_rao) + sell_fee
        codes = {row.code for row in _rows(session, BacktestWarning, run.id)}
        assert "sharpe_not_computed" in codes
        assert "fee_identity_mismatch" not in codes

        client = TestClient(create_app(lambda: session, auth=None, close_sessions=False))
        detail = client.get(f"/v1/backtests/{run.id}").json()
        assert detail["status"] == "completed"
        assert detail["final_value_rao"] == str(final)
        trades = client.get(f"/v1/backtests/{run.id}/trades").json()["rows"]
        assert trades[0]["fills"][0]["quality"] == "runtime_quote"
        page = client.get("/btbs", params={"run": run.id})
        assert page.status_code == 200
        assert "Final portfolio value (TAO)" in page.text
        assert "not annualized" in page.text
        assert "Spot round trip" in page.text
        assert "does not predict" in page.text
        assert "end_of_run" in page.text
        assert "<svg" in page.text
        assert 'method="post"' not in page.text
        listed = client.get("/v1/backtests", params={"strategy": "buy_and_hold", "netuid": NETUID, "status": "completed"}).json()
        assert [row["id"] for row in listed["rows"]] == [run.id]
        assert client.get("/v1/backtests", params={"status": "failed"}).json()["rows"] == []
    finally:
        _close(engine, connection, transaction, session)


def test_same_request_returns_the_stored_run_and_reproduces() -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        settings = _settings()
        first = run_backtest(session, settings, _spec(), Fetcher(), now=NOW)
        assert first.status == "completed"
        again_fetch = Fetcher()
        again = run_backtest(session, settings, _spec(), again_fetch, now=NOW)
        assert again.id == first.id
        assert again_fetch.calls == []
        assert session.scalars(select(func.count()).select_from(BacktestRun)).one() == 1

        other_fetch = Fetcher()
        other = run_backtest(session, settings, _spec(seed=1), other_fetch, now=NOW)
        assert other.id != first.id and other.run_key != first.run_key
        assert other_fetch.calls == []
        assert other.final_value_rao == first.final_value_rao
        assert other.net_pnl_rao == first.net_pnl_rao
        curve = lambda run_id: [(p.block_number, p.tao_equity_rao, p.cash_tao_rao) for p in _rows(session, BacktestEquityPoint, run_id)]
        assert curve(other.id) == curve(first.id)

        first.status = "running"
        session.commit()
        with pytest.raises(DuplicateRun):
            run_backtest(session, settings, _spec(), Fetcher(), now=NOW)
        resumed = run_backtest(session, settings, _spec(), Fetcher(), now=NOW, retry=True)
        assert resumed.id == first.id and resumed.status == "completed"
        assert len(_fills(session, first.id)) == 2
    finally:
        _close(engine, connection, transaction, session)


def test_rows_after_the_range_do_not_change_the_result() -> None:
    engine, connection, transaction, session = _open()
    try:
        lifecycle = _store(session)
        settings = _settings()
        run_backtest(session, settings, _spec(), Fetcher(), now=NOW)
        before = prepare(session, settings, _spec())
        result = simulate(before, quotes_for(session, before))
        for row in session.scalars(select(SubnetPoolSnapshot).where(SubnetPoolSnapshot.lifecycle_id == lifecycle.id, SubnetPoolSnapshot.block_number > BASE + LAST)):
            row.spot_price_rao = Decimal(1)
            row.tao_reserve_rao = Decimal(1)
        session.flush()
        after = prepare(session, settings, _spec())
        changed = simulate(after, quotes_for(session, after))
        assert after.key == before.key
        assert changed.final_value_rao == result.final_value_rao
        assert [(p.block_number, value) for p, value, _cash in changed.equity] == [(p.block_number, value) for p, value, _cash in result.equity]
    finally:
        _close(engine, connection, transaction, session)


@pytest.mark.parametrize(
    ("change", "spec", "code"),
    [
        (None, {"to_block": BASE + STORED + 4}, "beyond_ingestion"),
        (None, {"to_block": BASE + STORED + 4}, "range_not_stored"),
        ("drop_block", {}, "missing_block"),
        ("spec_494", {}, "unsupported_spec"),
        ("drop_spot", {}, "missing_spot"),
        (None, {"netuids": (NETUID + 1,)}, f"no_lifecycle:{NETUID + 1}"),
        (None, {"from_block": BASE + 10, "to_block": BASE + 2}, "reversed_range"),
    ],
)
def test_missing_or_unsupported_history_fails_with_a_reason(change, spec, code) -> None:
    engine, connection, transaction, session = _open()
    try:
        lifecycle = _store(session)
        if change == "drop_block":
            connection.exec_driver_sql(f"DELETE FROM btis.subnet_pool_snapshots WHERE block_number = {BASE + 12}")
            connection.exec_driver_sql(f"DELETE FROM btis.blocks WHERE block_number = {BASE + 12}")
        elif change == "spec_494":
            session.get(Block, BASE + 3).spec_version = 494
        elif change == "drop_spot":
            row = session.scalars(select(SubnetPoolSnapshot).where(SubnetPoolSnapshot.lifecycle_id == lifecycle.id, SubnetPoolSnapshot.block_number == BASE + 7)).one()
            row.spot_price_rao = None
        session.commit()
        fetch = Fetcher()
        run = run_backtest(session, _settings(), _spec(**spec), fetch, now=NOW)
        assert run.status == "failed"
        assert code in run.error.split(", ")
        assert fetch.calls == []
        assert code in {row.code for row in _rows(session, BacktestWarning, run.id)}
        assert _rows(session, BacktestOrder, run.id) == []
        assert _rows(session, BacktestMetric, run.id) == []
        assert run.final_value_rao is None and run.net_pnl_rao is None
    finally:
        _close(engine, connection, transaction, session)


def test_quote_failures_fail_the_run_and_retry_completes_it() -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        settings = _settings()
        unavailable = run_backtest(session, settings, _spec(), Fetcher(missing=True), now=NOW)
        assert unavailable.status == "failed"
        assert unavailable.error == "quote_unavailable"
        assert _rows(session, BacktestOrder, unavailable.id) == []
        refused = run_backtest(session, settings, _spec(), Fetcher(error=True), now=NOW, retry=True)
        assert refused.id == unavailable.id
        assert refused.error == "quote_fetch_failed"
        assert "archive endpoint refused" in " ".join(row.detail for row in _rows(session, BacktestWarning, refused.id))
        kept = run_backtest(session, settings, _spec(), Fetcher(), now=NOW)
        assert kept.id == unavailable.id and kept.status == "failed"
        done = run_backtest(session, settings, _spec(), Fetcher(), now=NOW, retry=True)
        assert done.id == unavailable.id
        assert done.status == "completed"
        assert done.error is None
        assert {row.code for row in _rows(session, BacktestWarning, done.id)} >= {"sharpe_not_computed"}
        assert "quote_fetch_failed" not in {row.code for row in _rows(session, BacktestWarning, done.id)}
    finally:
        _close(engine, connection, transaction, session)


def test_fee_identity_mismatch_is_recorded() -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        run = run_backtest(session, _settings(), _spec(), Fetcher(fee_offset=1), now=NOW)
        assert run.status == "completed"
        codes = [row.code for row in _rows(session, BacktestWarning, run.id)]
        assert codes.count("fee_identity_mismatch") == 2
    finally:
        _close(engine, connection, transaction, session)


def test_insufficient_capital_rejects_the_buy() -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        fetch = Fetcher()
        run = run_backtest(session, _settings(), _spec(capital_rao=5 * TAO), fetch, now=NOW)
        assert run.status == "completed"
        assert fetch.calls == []
        orders = _rows(session, BacktestOrder, run.id)
        assert {(order.action, order.status, order.rejection_reason) for order in orders} == {("BUY", "rejected", "insufficient_tao")}
        assert int(run.final_value_rao) == 5 * TAO
        assert int(run.net_pnl_rao) == 0
        assert "no_fills" in {row.code for row in _rows(session, BacktestWarning, run.id)}
    finally:
        _close(engine, connection, transaction, session)


def test_quote_policy_is_part_of_the_run_key() -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        settings = _settings()
        spec = _spec()
        fetched = prepare(session, settings, spec, quote_policy="runtime_fetch")
        stored = prepare(session, settings, spec, quote_policy="stored_only")
        assert fetched.key != stored.key
        assert fetched.snapshot["quote_policy"] == "runtime_fetch"
        assert stored.snapshot["quote_policy"] == "stored_only"
    finally:
        _close(engine, connection, transaction, session)


def test_stored_quotes_only_keeps_the_replay_and_records_disagreement(monkeypatch) -> None:
    engine, connection, transaction, session = _open()
    try:
        lifecycle = _store(session)
        settings = _settings()
        spec = _spec()
        block = prepare(session, settings, spec).window.points[0].block_number
        monkeypatch.setattr(
            "app.workers.backtest.load_stored_actions",
            lambda _session, strategy, from_block, to_block: {(lifecycle.id, block): StoredDecision("HOLD")},
        )
        fetch = Fetcher()
        run = run_backtest(session, settings, spec, fetch, now=NOW, stored_quotes_only=True)
        assert run.status == "completed", run.error
        assert run.execution_enabled is False
        assert fetch.calls == []
        orders = _rows(session, BacktestOrder, run.id)
        assert orders
        assert all(order.status == "rejected" and order.rejection_reason == "no_quote" for order in orders)
        assert orders[0].action == "BUY"
        warnings = {row.code: row.detail for row in _rows(session, BacktestWarning, run.id)}
        assert "stored HOLD, replay BUY" in warnings["signal_disagreement"]
        assert "no_stored_signal" in warnings
    finally:
        _close(engine, connection, transaction, session)


def test_a_missing_strategy_checkpoint_fails_before_a_quote_fetch() -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        session.connection().exec_driver_sql("DELETE FROM btss.strategy_checkpoints")
        fetch = Fetcher()
        run = run_backtest(session, _settings(), _spec(), fetch, now=NOW, require_checkpoint=True)
        assert run.status == "failed"
        assert run.error == "no_strategy_checkpoint"
        assert fetch.calls == []
        assert _rows(session, BacktestOrder, run.id) == []
        assert _rows(session, BacktestMetric, run.id) == []
    finally:
        _close(engine, connection, transaction, session)


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ({"strategy": "no_such_strategy"}, "unknown strategy"),
        ({"config": {"lookback": 3}}, "accepts no parameters"),
        ({"netuids": ()}, "netuid"),
        ({"capital_rao": 0}, "capital"),
        ({"order_size_rao": 3 * TAO}, "quotes.sizes_tao"),
    ],
)
def test_invalid_requests_raise_before_any_row(spec, message) -> None:
    engine, connection, transaction, session = _open()
    try:
        _store(session)
        with pytest.raises(ConfigError, match=message):
            run_backtest(session, _settings(), _spec(**spec), Fetcher(), now=NOW)
        assert session.scalars(select(func.count()).select_from(BacktestRun)).one() == 0
    finally:
        _close(engine, connection, transaction, session)
