"""Parse captured Finney payloads for specs 491 and 492. No network and no SDK.

The spec 492 metadata comparison kept the same stake, transfer, and fee event fields as spec 491. These functions decode that shape. A later spec is not implied.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.core.errors import ParseError

FEE_RATE_DENOMINATOR = 65535


@dataclass(frozen=True)
class ParsedHeader:
    number: int
    parent_hash: str
    block_hash: str | None
    timestamp: datetime | None


@dataclass(frozen=True)
class StakeLeg:
    coldkey: str
    hotkey: str
    tao_rao: int
    alpha_rao: int
    netuid: int
    fee_rao: int
    attribute_shape: str


def parse_header(payload: dict) -> ParsedHeader:
    """Finalized header. Subscription payloads have parentHash and no hash."""
    if "number" not in payload:
        raise ParseError("header missing number")
    parent = payload.get("parentHash", payload.get("parent_hash"))
    if not parent:
        raise ParseError("header missing parentHash")
    stamp = payload.get("timestamp_ms")
    timestamp = None
    if stamp is not None:
        timestamp = datetime.fromtimestamp(int(stamp) / 1000, tz=timezone.utc)
    block_hash = payload.get("hash")
    return ParsedHeader(int(payload["number"]), str(parent), None if block_hash is None else str(block_hash), timestamp)


def parse_stake_added(attributes: list | tuple) -> StakeLeg:
    return _parse_stake_tuple(attributes, "tuple")


def parse_stake_removed(attributes: list | tuple) -> StakeLeg:
    return _parse_stake_tuple(attributes, "tuple")


def parse_gamma_bits(value: Any) -> int | None:
    """SubnetGammaPrice bits. NULL when the storage item was absent."""
    if value is None:
        return None
    if isinstance(value, dict):
        if "bits" not in value:
            raise ParseError("gamma price object missing bits")
        return int(value["bits"])
    return int(value)


def fee_matches(gross_rao: int, fee_rao: int, fee_rate: int = 33) -> bool:
    """Floor division observed on the captured spec 491 and spec 492 stake events."""
    return fee_rao == (gross_rao * fee_rate) // FEE_RATE_DENOMINATOR


def storage_missing_message(payload: dict) -> str:
    message = str(payload.get("state_error", ""))
    if "StorageFunctionNotFound" not in message:
        raise ParseError("payload is not a StorageFunctionNotFound record")
    return message


def _parse_stake_tuple(attributes: list | tuple, shape: str) -> StakeLeg:
    if not isinstance(attributes, (list, tuple)) or len(attributes) != 6:
        raise ParseError("stake event must be a 6-field tuple")
    coldkey, hotkey, tao_rao, alpha_rao, netuid, fee_rao = attributes
    return StakeLeg(
        str(coldkey),
        str(hotkey),
        int(tao_rao),
        int(alpha_rao),
        int(netuid),
        int(fee_rao),
        shape,
    )
