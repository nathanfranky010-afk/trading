"""Golden parses for events captured from Finney spec 493. No socket."""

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
from app.blockchain.spec_gate import SUPPORTED_SPECS
from app.config.loader import project_root
from app.processing.flows import FORMULA_VERSIONS as FLOW_VERSIONS
from app.processing.trades import FORMULA_VERSIONS as TRADE_VERSIONS

FIXTURES = project_root() / "tests" / "fixtures" / "chain" / "spec-493"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_every_fixture_is_from_spec_493() -> None:
    for path in FIXTURES.glob("*.json"):
        assert json.loads(path.read_text(encoding="utf-8"))["spec_version"] == 493, path.name
    assert 493 in SUPPORTED_SPECS
    assert TRADE_VERSIONS[493] == "stake-event-spec493-v1"
    assert FLOW_VERSIONS[493] == "capital-flow-spec493-v1"


def test_header_matches_the_captured_finalized_block() -> None:
    header = parse_header(_load("header.json"))
    assert header.number == 9_552_214
    assert header.parent_hash == "0x96c041b283c21ccba8d6e2bbeee2154680c16dd9eea4b58eca6ccaf2d0593495"
    assert header.block_hash == "0xf07a282fe225e2b8afa981bc126689aa6f3c01233e83d79dc767c6df691bb920"
    assert header.timestamp == datetime(2026, 11, 21, 3, 6, 36, tzinfo=timezone.utc)


def test_subscription_header_has_a_parent_and_no_hash() -> None:
    payload = _load("subscription_header.json")
    assert "hash" not in payload["raw_keys"]
    header = parse_header(payload)
    assert header.number == 9_552_215
    assert header.parent_hash == "0xf07a282fe225e2b8afa981bc126689aa6f3c01233e83d79dc767c6df691bb920"
    assert header.block_hash is None


def test_stake_added_tuple_matches_the_observed_fee() -> None:
    leg = parse_stake_added(_load("stake_added.json")["sample"])
    observed = _load("fee_identity.json")["StakeAdded"]
    assert leg.tao_rao == 4_173_548_585
    assert leg.alpha_rao == 112_240_515_445
    assert leg.netuid == 8
    assert leg.fee_rao == 2_101_580
    assert observed["fee_rate"] == 33
    assert observed["identity"] is True
    assert fee_matches(leg.tao_rao, leg.fee_rao, observed["fee_rate"])


def test_stake_removed_tuple_matches_the_observed_fee() -> None:
    leg = parse_stake_removed(_load("stake_removed.json")["sample"])
    observed = _load("fee_identity.json")["StakeRemoved"]
    assert leg.tao_rao == 29_720_175_077
    assert leg.alpha_rao == 3_291_384_921_208
    assert leg.netuid == 48
    assert leg.fee_rao == 1_658_204_366
    assert observed["identity"] is True
    assert fee_matches(leg.alpha_rao + leg.fee_rao, leg.fee_rao, observed["fee_rate"])


def test_gamma_bits_and_named_events_match_the_capture() -> None:
    assert parse_gamma_bits(_load("gamma.json")["value"]) == 107_760_440_873_902_472
    assert "SubnetGammaIn" in storage_missing_message(_load("storage_missing.json"))
    transfer = _load("transfer.json")["sample"]
    assert set(transfer) == {"from", "to", "amount"}
    assert transfer["amount"] == 29_720_175_077
    moved = _load("stake_and_hotkey_transferred.json")
    assert moved["block"] == 9_549_419
    assert moved["sample"]["origin_netuid"] == moved["sample"]["destination_netuid"] == 44
    assert moved["sample"]["amount"] == 15_238_057
    fee = _load("transaction_fee_paid.json")
    assert fee["keys"] == ["who", "actual_fee", "tip"]
    assert fee["observed_actual_fee"] == 113_304
    dynamic = _load("dynamic_1.json")
    assert dynamic["emission"] == 0
    assert dynamic["tao_in_emission"] == 54_343
    assert dynamic["moving_price"]["bits"] == 25_165_181
    assert _load("dynamic_0.json")["netuid"] == 0
