"""Golden parses for the spec 491 fixtures."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.blockchain.parse import (
    fee_matches,
    parse_gamma_bits,
    parse_header,
    parse_stake_added,
    parse_stake_removed,
    storage_missing_message,
)
from app.config.loader import project_root

FIXTURES = project_root() / "tests" / "fixtures" / "chain" / "spec-491"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_header_parent_and_timestamp_match_the_finalized_block() -> None:
    header = parse_header(_load("header.json"))
    assert header.number == 9_541_273
    assert header.parent_hash == "0x2ede03f590b75e0de43ae676b3cecbe9ed87ac4fe14acfeb0ca8329a55318f44"
    assert header.block_hash == "0x55bdc1c30917dd69bf6ab82264c9f39c4c89ad6af40256ea24e8b99c253a8bfd"
    assert header.timestamp == datetime(2026, 11, 19, 14, 37, 12, tzinfo=timezone.utc)


def test_subscription_header_has_a_parent_and_no_hash() -> None:
    payload = _load("subscription_header.json")
    assert "hash" not in payload["raw_keys"]
    header = parse_header(payload)
    assert header.number == 9_541_276
    assert header.parent_hash == "0x387b80fde3ef1d9624086739d5c16f496bb9779099f0cda6868f4a072df3c63c"
    assert header.block_hash is None
    assert header.timestamp is None


def test_stake_added_tuple_matches_the_fee_identity() -> None:
    sample = _load("stake_added.json")["sample"]
    leg = parse_stake_added(sample)
    assert leg.coldkey == "5DM2fAe1Tfmc9jxn2Yz8hshJUXzGeU2ZSdXYFyJgFQWA5rvo"
    assert leg.hotkey == "5GKH9FPPnWSUoeeTJp19wVtd84XqFW4pyK2ijV2GsFbhTrP1"
    assert leg.tao_rao == 3_989_600_000
    assert leg.alpha_rao == 64_975_546_444
    assert leg.netuid == 64
    assert leg.fee_rao == 2_008_953
    assert fee_matches(leg.tao_rao, leg.fee_rao)


def test_stake_removed_tuple_matches_the_fee_identity() -> None:
    leg = parse_stake_removed(_load("stake_removed.json")["sample"])
    assert leg.tao_rao == 7_838_895
    assert leg.alpha_rao == 1_214_498_135
    assert leg.fee_rao == 611_865
    assert leg.netuid == 83
    assert fee_matches(leg.alpha_rao + leg.fee_rao, leg.fee_rao)


def test_gamma_bits_match_the_spec_491_read() -> None:
    assert parse_gamma_bits(_load("gamma.json")["value"]) == 108_763_626_747_922_982


def test_missing_storage_message_is_recognized() -> None:
    message = storage_missing_message(_load("storage_missing.json"))
    assert message == "StorageFunctionNotFound: storage function SubtensorModule.SubnetTAO not found"


def test_named_events_keep_their_documented_keys() -> None:
    transfer = _load("transfer.json")["sample"]
    assert set(transfer) == {"from", "to", "amount"}
    moved = _load("stake_and_hotkey_transferred.json")["sample"]
    assert moved["origin_netuid"] == moved["destination_netuid"] == 9
    fee = _load("transaction_fee_paid.json")
    assert fee["keys"] == ["who", "actual_fee", "tip"]
    assert fee["observed_actual_fee"] == 0
    dynamic = _load("dynamic_1.json")
    assert dynamic["emission"] == 0
    assert dynamic["tao_in_emission"] == 63188
    assert dynamic["moving_price"]["bits"] == 25311106
    assert Path(FIXTURES / "dynamic_0.json").is_file()
