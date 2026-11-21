"""Finalized collector recovery. Database cases roll back on btis_test."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from isolation import hide_committed
from sqlalchemy.pool import NullPool

from app.collectors.blocks.decode import BlockBundle, PoolView, normalize_events, normalize_extrinsics
from app.collectors.blocks.loop import Header, ingest, next_header
from app.collectors.blocks.store import checkpoint, stage_block
from app.config.loader import project_root
from app.database.models import (
    Block,
    BlockchainEvent,
    Extrinsic,
    SubnetLifecycle,
    SubnetPoolSnapshot,
)

WHEN = datetime(2026, 11, 19, 14, 37, 12, tzinfo=timezone.utc)
BASE = 9_000_200


def _bundle(number: int, *, parent: str, extrinsics=None, events=None, pools=None) -> BlockBundle:
    raw_events = normalize_events(events or [])
    raw_extrinsics = normalize_extrinsics(extrinsics or [], raw_events)
    return BlockBundle(
        number=number,
        block_hash=f"0x{number:064x}",
        parent_hash=parent,
        block_time=WHEN,
        spec_version=491,
        extrinsics=raw_extrinsics,
        events=raw_events,
        pools=pools or [],
    )


def test_repeated_sdk_event_index_stays_unique() -> None:
    rows = normalize_events(
        [
            {
                "event_index": 7,
                "phase": "Initialization",
                "module_id": "SubtensorModule",
                "event_id": "WeightsSet",
                "attributes": [2, 124],
            },
            {
                "event_index": 7,
                "phase": "Initialization",
                "module_id": "SubtensorModule",
                "event_id": "TimelockedWeightsRevealed",
                "attributes": {"data": "a\u0000b"},
            },
        ]
    )
    assert [row.event_index for row in rows] == [0, 1]
    assert rows[1].attributes["data"] == "a\\u0000b"


def test_a_raw_multiaddress_keeps_no_ss58_signer_and_stores_the_address() -> None:
    doc = json.loads((project_root() / "tests/fixtures/chain/spec-493/raw_signer.json").read_text(encoding="utf-8"))
    rows = normalize_extrinsics(doc["extrinsics"], [])
    assert [(row.module, row.function) for row in rows] == [
        ("MevShield", "submit_encrypted"),
        ("SubtensorModule", "add_stake_limit"),
    ]
    for row, raw in zip(rows, doc["extrinsics"]):
        assert set(raw["address"]) == {"Raw"}
        assert row.signer is None
        assert row.call_json["signer_address"] == raw["address"]
        assert row.decode_status == "decoded"
    signed = normalize_extrinsics([{"address": {"Id": "5Cw8eqWUsWJvg8Z3pXhQu4KJCgWob5TcSbceDWs63pMiTkro"}, "call": {}}], [])
    assert signed[0].signer == "5Cw8eqWUsWJvg8Z3pXhQu4KJCgWob5TcSbceDWs63pMiTkro"
    assert "signer_address" not in signed[0].call_json


def test_poll_fallback_after_subscription_silence() -> None:
    async def silent():
        await asyncio.Event().wait()
        yield Header(1, "0xparent", None)

    async def poll() -> Header:
        return Header(5, "0xparent", "0xhash")

    found = asyncio.run(next_header(silent(), poll, 0.01))
    assert found is not None
    assert found.number == 5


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


def test_collector_recovery_cases() -> None:
    engine = _prepare(_database_url())
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, blocks=True)
            session = Session(bind=connection)
            session.add(
                SubnetLifecycle(
                    netuid=1,
                    registered_at_block=1_497_824,
                    mechanism=1,
                    market_kind="alpha_amm",
                    first_seen_block=BASE,
                )
            )
            session.flush()
            first = _bundle(BASE, parent="0x" + "11" * 32)
            assert ingest(session, first) == "staged"
            assert ingest(session, first) == "duplicate"
            assert session.scalar(select(func.count()).select_from(Block).where(Block.block_number == BASE)) == 1
            assert checkpoint(session) == (BASE, first.block_hash)

            middle = _bundle(BASE + 1, parent=first.block_hash)
            gap_tip = _bundle(BASE + 2, parent=middle.block_hash)
            assert ingest(session, gap_tip, bundles={BASE + 1: middle}) == "staged"
            assert checkpoint(session)[0] == BASE + 2

            forked = BlockBundle(
                number=BASE + 2,
                block_hash="0x" + "ab" * 32,
                parent_hash=middle.block_hash,
                block_time=WHEN,
                spec_version=491,
                extrinsics=[],
                events=[],
            )
            assert ingest(session, forked) == "staged"
            assert session.get(Block, BASE + 2).block_hash == forked.block_hash
            assert checkpoint(session) == (BASE + 2, forked.block_hash)

            failed = _bundle(
                BASE + 3,
                parent=forked.block_hash,
                extrinsics=[
                    {
                        "extrinsic_hash": "0x" + "01" * 32,
                        "call": {"call_module": "Timestamp", "call_function": "set", "call_args": []},
                    },
                    {
                        "extrinsic_hash": "0x" + "02" * 32,
                        "call": {
                            "call_module": "SubtensorModule",
                            "call_function": "set_mechanism_weights",
                            "call_args": [],
                        },
                    },
                ],
                events=[
                    {
                        "phase": "ApplyExtrinsic",
                        "extrinsic_idx": 0,
                        "module_id": "System",
                        "event_id": "ExtrinsicSuccess",
                        "attributes": {"dispatch_info": {}},
                        "event_index": 0,
                    },
                    {
                        "phase": "ApplyExtrinsic",
                        "extrinsic_idx": 0,
                        "module_id": "TransactionPayment",
                        "event_id": "TransactionFeePaid",
                        "attributes": {"who": "5A", "actual_fee": 0, "tip": 0},
                        "event_index": 1,
                    },
                    {
                        "phase": "ApplyExtrinsic",
                        "extrinsic_idx": 1,
                        "module_id": "System",
                        "event_id": "ExtrinsicFailed",
                        "attributes": [],
                        "event_index": 2,
                    },
                ],
            )
            ingest(session, failed)
            rows = session.scalars(
                select(Extrinsic).where(Extrinsic.block_number == BASE + 3).order_by(Extrinsic.extrinsic_index)
            ).all()
            assert rows[0].success is True
            assert int(rows[0].fee_rao) == 0
            assert rows[1].success is False

            nested = _bundle(
                BASE + 4,
                parent=failed.block_hash,
                extrinsics=[
                    {
                        "extrinsic_hash": "0x" + "03" * 32,
                        "call": {
                            "call_module": "Utility",
                            "call_function": "batch_all",
                            "call_args": [
                                {
                                    "name": "calls",
                                    "value": [
                                        {
                                            "call_module": "Balances",
                                            "call_function": "transfer_keep_alive",
                                            "call_args": [],
                                        }
                                    ],
                                }
                            ],
                        },
                    }
                ],
                events=[
                    {
                        "phase": "ApplyExtrinsic",
                        "extrinsic_idx": 0,
                        "module_id": "System",
                        "event_id": "ExtrinsicSuccess",
                        "attributes": {},
                        "event_index": 0,
                    }
                ],
            )
            ingest(session, nested)
            stored = session.scalars(select(Extrinsic).where(Extrinsic.block_number == BASE + 4)).one()
            inner = stored.call_json["call_args"][0]["value"][0]
            assert inner["call_module"] == "Balances"
            assert inner["call_function"] == "transfer_keep_alive"

            shield = _bundle(
                BASE + 5,
                parent=nested.block_hash,
                extrinsics=[
                    {
                        "extrinsic_hash": "0x" + "04" * 32,
                        "call": {
                            "call_module": "MevShield",
                            "call_function": "submit_encrypted",
                            "call_args": [{"name": "ciphertext", "value": "0xabcd"}],
                        },
                    }
                ],
                events=[
                    {
                        "phase": "ApplyExtrinsic",
                        "extrinsic_idx": 0,
                        "module_id": "MevShield",
                        "event_id": "EncryptedSubmitted",
                        "attributes": {"length": 2},
                        "event_index": 0,
                    }
                ],
            )
            ingest(session, shield)
            shielded = session.scalars(select(Extrinsic).where(Extrinsic.block_number == BASE + 5)).one()
            assert shielded.call_json["ciphertext_length"] == 2
            assert "coldkey" not in shielded.call_json
            names = session.scalars(
                select(BlockchainEvent.event_name).where(BlockchainEvent.block_number == BASE + 5)
            ).all()
            assert names == ["EncryptedSubmitted"]

            pooled = _bundle(
                BASE + 6,
                parent=shield.block_hash,
                pools=[
                    PoolView(
                        netuid=1,
                        dynamic_info={
                            "netuid": 1,
                            "tao_in": 21925621571187,
                            "alpha_in": 3690000191120854,
                            "alpha_out": 2693528360769670,
                            "tao_in_emission": 63188,
                            "alpha_in_emission": 10634350,
                            "alpha_out_emission": 1000000000,
                            "pending_alpha_emission": 23702361900,
                            "pending_root_emission": 0,
                            "subnet_volume": 858180347280373,
                            "moving_price": {"bits": 25311106},
                            "emission": 0,
                        },
                        spot_price_rao=5_941_902,
                    )
                ],
            )
            ingest(session, pooled)
            pool = session.scalars(
                select(SubnetPoolSnapshot).where(SubnetPoolSnapshot.block_number == BASE + 6)
            ).one()
            assert pool.tao_reserve_rao == 21925621571187
            assert pool.gamma_price_bits is None
            assert pool.dynamic_info["emission"] == 0

            with pytest.raises(RuntimeError, match="disk"):
                stage_block(session, _bundle(BASE + 7, parent=pooled.block_hash))
                raise RuntimeError("disk")
            transaction.rollback()

        with engine.connect() as connection:
            left = connection.execute(
                text("SELECT count(*) FROM btis.blocks WHERE block_number BETWEEN :n AND :m"),
                {"n": BASE, "m": BASE + 100},
            ).scalar_one()
            tip = connection.execute(
                text("SELECT last_block FROM btis.collection_checkpoints WHERE stream = 'live_blocks'")
            ).scalar_one_or_none()
        assert left == 0
        assert tip is None or not BASE <= tip <= BASE + 100
    finally:
        engine.dispose()


def test_cancel_before_commit_leaves_the_checkpoint() -> None:
    engine = _prepare(_database_url())

    async def attempt() -> None:
        started = asyncio.Event()
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)

            async def work() -> None:
                stage_block(session, _bundle(BASE + 20, parent="0x" + "22" * 32))
                started.set()
                await asyncio.Event().wait()
                transaction.commit()

            task = asyncio.create_task(work())
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            transaction.rollback()

    try:
        asyncio.run(attempt())
        with engine.connect() as connection:
            left = connection.execute(
                text("SELECT count(*) FROM btis.blocks WHERE block_number = :n"),
                {"n": BASE + 20},
            ).scalar_one()
        assert left == 0
    finally:
        engine.dispose()
