"""Normalize one finalized block into raw rows. Market trades are not created here."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

NESTED_CALLS = {
    ("Utility", "batch"),
    ("Utility", "batch_all"),
    ("Utility", "force_batch"),
    ("Utility", "as_derivative"),
    ("Utility", "if_else"),
    ("Proxy", "proxy"),
    ("Multisig", "as_multi"),
    ("Multisig", "approve_as_multi"),
    ("Multisig", "as_multi_threshold_1"),
}


@dataclass
class RawEvent:
    event_index: int
    extrinsic_index: int | None
    phase: str
    module: str
    event_name: str
    attributes: Any
    attribute_shape: str
    topics: Any = None


@dataclass
class RawExtrinsic:
    index: int
    extrinsic_hash: str | None
    module: str | None
    function: str | None
    signer: str | None
    success: bool | None
    fee_rao: int | None
    tip_rao: int | None
    call_json: dict | None
    decode_status: str


@dataclass
class PoolView:
    netuid: int
    dynamic_info: dict
    spot_price_rao: int | None = None
    gamma_price_bits: int | None = None
    fee_rate: int | None = None
    quote_weight_bits: int | None = None


@dataclass
class BlockBundle:
    number: int
    block_hash: str
    parent_hash: str
    block_time: datetime
    spec_version: int
    extrinsics: list[RawExtrinsic]
    events: list[RawEvent]
    pools: list[PoolView] = field(default_factory=list)
    state_root: str | None = None
    extrinsics_root: str | None = None
    spec_name: str | None = None


def json_safe(value: Any) -> Any:
    """PostgreSQL JSON rejects U+0000. Keep the byte as the characters \\u0000."""
    if isinstance(value, str):
        return value.replace("\u0000", "\\u0000")
    if isinstance(value, dict):
        return {
            json_safe(key) if isinstance(key, str) else key: json_safe(item)
            for key, item in value.items()
        }
    if isinstance(value, tuple):
        return tuple(json_safe(item) for item in value)
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def normalize_events(raw_events: list[dict]) -> list[RawEvent]:
    events: list[RawEvent] = []
    for index, raw in enumerate(raw_events):
        phase, extrinsic_index = _phase(raw)
        module = str(raw.get("module_id") or raw.get("module") or "")
        name = str(raw.get("event_id") or raw.get("event_name") or "")
        attributes = raw.get("attributes")
        events.append(
            RawEvent(
                event_index=index,
                extrinsic_index=extrinsic_index,
                phase=phase,
                module=module,
                event_name=name,
                attributes=json_safe(attributes),
                attribute_shape="named" if isinstance(attributes, dict) else "tuple",
                topics=json_safe(raw.get("topics")),
            )
        )
    return events


def normalize_extrinsics(raw_extrinsics: list[dict | None], events: list[RawEvent]) -> list[RawExtrinsic]:
    rows: list[RawExtrinsic] = []
    for index, raw in enumerate(raw_extrinsics):
        if raw is None:
            rows.append(
                RawExtrinsic(
                    index=index,
                    extrinsic_hash=None,
                    module=None,
                    function=None,
                    signer=None,
                    success=_success(index, events),
                    fee_rao=None,
                    tip_rao=None,
                    call_json=None,
                    decode_status="undecodable",
                )
            )
            continue
        call = raw.get("call") or {}
        fee, tip = _fee(index, events)
        address = raw.get("signer") or raw.get("address")
        signer = _ss58(address)
        document = normalize_call(call, raw.get("extrinsic_hash"))
        if address is not None and signer is None:
            document["signer_address"] = address
        rows.append(
            RawExtrinsic(
                index=index,
                extrinsic_hash=raw.get("extrinsic_hash"),
                module=call.get("call_module"),
                function=call.get("call_function"),
                signer=signer,
                success=_success(index, events),
                fee_rao=fee,
                tip_rao=tip,
                call_json=json_safe(document),
                decode_status="decoded",
            )
        )
    return rows


def _ss58(address: Any) -> str | None:
    """`MultiAddress::Id` is an SS58 account. Other variants such as `Raw` have no SS58 form."""
    if isinstance(address, str):
        return address
    if isinstance(address, dict) and set(address) == {"Id"} and isinstance(address["Id"], str):
        return address["Id"]
    return None


def normalize_call(call: dict, extrinsic_hash: str | None = None) -> dict:
    module = call.get("call_module")
    function = call.get("call_function")
    args = []
    for arg in call.get("call_args") or []:
        value = arg.get("value")
        if (module, function) in NESTED_CALLS:
            value = _nest(value)
        args.append({"name": arg.get("name"), "value": value})
    document = {"call_module": module, "call_function": function, "call_args": args}
    if module == "MevShield" and function == "submit_encrypted":
        document["ciphertext_length"] = _ciphertext_length(call)
        document["extrinsic_hash"] = extrinsic_hash
    return document


def _nest(value: Any) -> Any:
    if isinstance(value, dict) and "call_module" in value:
        return normalize_call(value)
    if isinstance(value, list):
        return [normalize_call(item) if isinstance(item, dict) and "call_module" in item else item for item in value]
    return value


def _ciphertext_length(call: dict) -> int | None:
    for arg in call.get("call_args") or []:
        if arg.get("name") not in {"ciphertext", "ciphertext_bytes"}:
            continue
        value = arg.get("value")
        if isinstance(value, (bytes, bytearray)):
            return len(value)
        if isinstance(value, str):
            text = value[2:] if value.startswith("0x") else value
            return len(text) // 2
        if isinstance(value, list):
            return len(value)
    return None


def _phase(raw: dict) -> tuple[str, int | None]:
    phase = raw.get("phase")
    index = raw.get("extrinsic_idx", raw.get("extrinsic_index"))
    if isinstance(phase, dict):
        if "ApplyExtrinsic" in phase:
            return "ApplyExtrinsic", int(phase["ApplyExtrinsic"])
        name = next(iter(phase))
        return str(name), None if index is None else int(index)
    return str(phase or "Unknown"), None if index is None else int(index)


def _success(index: int, events: list[RawEvent]) -> bool | None:
    failed = False
    succeeded = False
    for event in events:
        if event.extrinsic_index != index or event.module != "System":
            continue
        if event.event_name == "ExtrinsicFailed":
            failed = True
        elif event.event_name == "ExtrinsicSuccess":
            succeeded = True
    if failed:
        return False
    if succeeded:
        return True
    return None


def _fee(index: int, events: list[RawEvent]) -> tuple[int | None, int | None]:
    for event in events:
        if event.extrinsic_index != index or event.event_name != "TransactionFeePaid":
            continue
        attributes = event.attributes if isinstance(event.attributes, dict) else {}
        fee = attributes.get("actual_fee")
        tip = attributes.get("tip")
        return (None if fee is None else int(fee), None if tip is None else int(tip))
    return None, None
