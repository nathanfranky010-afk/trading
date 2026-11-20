"""Golden parses for events captured from Finney spec 492. No socket."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app.blockchain.parse import (
    fee_matches,
    parse_gamma_bits,
    parse_header,
    parse_stake_added,
    parse_stake_removed,
    storage_missing_message,
)
from app.config.loader import project_root

FIXTURES = project_root() / "tests" / "fixtures" / "chain" / "spec-492"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_header_matches_the_captured_finalized_block() -> None:
    header = parse_header(_load("header.json"))
    assert header.number == 9_544_583
    assert header.parent_hash == "0xf77a56798c38c3dfe85d9c432e1ddecfbcba6d54c031ecd5ee8fa62c79ce14ca"
    assert header.block_hash == "0x5d645151e96f1cf506c5ed96cd2114ca1b8d95ad435eb51a80ee832deb2cf0c4"
    assert header.timestamp == datetime(2026, 11, 20, 1, 39, 12, tzinfo=timezone.utc)


def test_subscription_header_has_a_parent_and_no_hash() -> None:
    payload = _load("subscription_header.json")
    assert "hash" not in payload["raw_keys"]
    header = parse_header(payload)
    assert header.number == 9_544_585
    assert header.parent_hash == "0x2fbfc0688f381e3d09414bffc56c4a086d6db5caa453204ddeb21d88a9c698fb"
    assert header.block_hash is None


def test_stake_added_tuple_matches_the_observed_fee() -> None:
    sample = _load("stake_added.json")["sample"]
    observed = _load("fee_identity.json")["StakeAdded"]
    leg = parse_stake_added(sample)
    assert leg.tao_rao == 2_000_000_000
    assert leg.alpha_rao == 118_832_851_474
    assert leg.netuid == 80
    assert leg.fee_rao == 1_007_095
    assert observed["fee_rate"] == 33
    assert observed["identity"] is True
    assert fee_matches(leg.tao_rao, leg.fee_rao, observed["fee_rate"])


def test_stake_removed_tuple_matches_the_observed_fee() -> None:
    leg = parse_stake_removed(_load("stake_removed.json")["sample"])
    observed = _load("fee_identity.json")["StakeRemoved"]
    assert leg.tao_rao == 11_684_995_745
    assert leg.alpha_rao == 5_010_936_413_600
    assert leg.netuid == 119
    assert leg.fee_rao == 2_524_516_833
    assert observed["identity"] is True
    assert fee_matches(leg.alpha_rao + leg.fee_rao, leg.fee_rao, observed["fee_rate"])


def test_gamma_bits_and_named_events_match_the_capture() -> None:
    assert parse_gamma_bits(_load("gamma.json")["value"]) == 108_275_622_761_905_206
    message = storage_missing_message(_load("storage_missing.json"))
    assert "SubnetGammaIn" in message
    transfer = _load("transfer.json")["sample"]
    assert set(transfer) == {"from", "to", "amount"}
    assert transfer["amount"] == 2_000_000_000
    moved = _load("stake_and_hotkey_transferred.json")["sample"]
    assert moved["origin_netuid"] == moved["destination_netuid"] == 47
    assert moved["amount"] == 2_968_378
    fee = _load("transaction_fee_paid.json")
    assert fee["keys"] == ["who", "actual_fee", "tip"]
    assert fee["observed_actual_fee"] == 113_308
    dynamic = _load("dynamic_1.json")
    assert dynamic["spec_version"] == 492
    assert dynamic["emission"] == 0
    assert dynamic["tao_in_emission"] == 68_685
    assert dynamic["moving_price"]["bits"] == 25_255_203
    assert _load("dynamic_0.json")["netuid"] == 0
