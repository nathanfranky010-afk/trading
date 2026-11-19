"""Open and close subnet lifecycles from NetworksAdded."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.subnets.decode import decode_chain_text
from app.core.errors import ParseError
from app.database.models import (
    Subnet,
    SubnetLifecycle,
    SubnetMetadataHistory,
    SubnetSnapshot,
)

ROOT_NETUID = 0


@dataclass(frozen=True)
class SubnetObservation:
    netuid: int
    registered_at_block: int
    mechanism: int
    spec_version: int
    owner_coldkey: str | None = None
    owner_hotkey: str | None = None
    symbol: str | None = None
    name: str | None = None
    identity: dict | None = None
    tempo: int | None = None
    neuron_count: int | None = None
    burn_rao: int | None = None
    hyperparameters: Any = None


def market_kind(netuid: int, mechanism: int) -> str:
    if netuid == ROOT_NETUID:
        return "root"
    if mechanism == 1:
        return "alpha_amm"
    raise ParseError(f"netuid {netuid} mechanism {mechanism} has no market kind")


def hyperparameter_document(spec_version: int, values: Any) -> dict:
    return {"spec_version": spec_version, "values": values}


async def read_subnet_observations(reader, *, height: int, spec_version: int) -> list[SubnetObservation]:
    """Read the added set and the identity fields used to open a lifecycle."""
    added = _true_netuids(await reader.map("SubtensorModule", "NetworksAdded", height))
    registered = _int_map(await reader.map("SubtensorModule", "NetworkRegisteredAt", height))
    mechanisms = _int_map(await reader.map("SubtensorModule", "SubnetMechanism", height))
    coldkeys = _text_map(await reader.map("SubtensorModule", "SubnetOwner", height))
    hotkeys = _text_map(await reader.map("SubtensorModule", "SubnetOwnerHotkey", height))
    symbols = _text_map(await reader.map("SubtensorModule", "TokenSymbol", height))
    tempos = _optional_int_map(await reader.map("SubtensorModule", "Tempo", height))
    burns = _optional_int_map(await reader.map("SubtensorModule", "Burn", height))
    neurons = _optional_int_map(await reader.map("SubtensorModule", "SubnetworkN", height))
    identities = _identity_map(await reader.map("SubtensorModule", "SubnetIdentitiesV3", height))
    observations: list[SubnetObservation] = []
    for netuid in added:
        if netuid not in registered:
            if netuid == ROOT_NETUID:
                registered_at = 0
            else:
                raise ParseError(f"netuid {netuid} is added and has no NetworkRegisteredAt")
        else:
            registered_at = registered[netuid]
        if netuid not in mechanisms:
            raise ParseError(f"netuid {netuid} is added and has no SubnetMechanism")
        identity = identities.get(netuid)
        name = None
        if isinstance(identity, dict):
            name = decode_chain_text(identity.get("subnet_name"))
        hyperparameters = await reader.runtime(
            "SubnetInfoRuntimeApi",
            "get_subnet_hyperparams_v3",
            [netuid],
            height,
        )
        observations.append(
            SubnetObservation(
                netuid=netuid,
                registered_at_block=registered_at,
                mechanism=mechanisms[netuid],
                spec_version=spec_version,
                owner_coldkey=coldkeys.get(netuid),
                owner_hotkey=hotkeys.get(netuid),
                symbol=symbols.get(netuid),
                name=name,
                identity=identity,
                tempo=tempos.get(netuid),
                neuron_count=neurons.get(netuid),
                burn_rao=burns.get(netuid),
                hyperparameters=hyperparameters,
            )
        )
    return observations


def apply_discovery(session: Session, observations: list[SubnetObservation], height: int) -> None:
    """Upsert lifecycles for one finalized height. The block row must already exist."""
    open_rows = session.scalars(
        select(SubnetLifecycle).where(SubnetLifecycle.ended_block.is_(None))
    ).all()
    by_netuid = {row.netuid: row for row in open_rows}
    seen: set[int] = set()
    for observation in observations:
        seen.add(observation.netuid)
        kind = market_kind(observation.netuid, observation.mechanism)
        current = by_netuid.get(observation.netuid)
        if current is not None and current.registered_at_block != observation.registered_at_block:
            current.ended_block = height
            current.end_reason = "registered_at_changed"
            session.flush()
            current = None
        if current is None:
            current = SubnetLifecycle(
                netuid=observation.netuid,
                registered_at_block=observation.registered_at_block,
                mechanism=observation.mechanism,
                market_kind=kind,
                first_seen_block=height,
                owner_coldkey=observation.owner_coldkey,
                owner_hotkey=observation.owner_hotkey,
            )
            session.add(current)
            session.flush()
            by_netuid[observation.netuid] = current
        else:
            current.mechanism = observation.mechanism
            current.market_kind = kind
            current.owner_coldkey = observation.owner_coldkey
            current.owner_hotkey = observation.owner_hotkey
        _record_changes(session, current, observation, height)
        _upsert_projection(session, current, observation, height)
        _upsert_snapshot(session, current, observation, height)
    for netuid, row in by_netuid.items():
        if netuid in seen or row.ended_block is not None:
            continue
        row.ended_block = height
        row.end_reason = "absent_from_networks_added"
        projection = session.get(Subnet, netuid)
        if projection is not None:
            session.delete(projection)
    session.flush()


def _record_changes(session: Session, lifecycle: SubnetLifecycle, observation: SubnetObservation, height: int) -> None:
    fields = {
        "symbol": observation.symbol,
        "identity": observation.identity,
        "owner_coldkey": observation.owner_coldkey,
        "owner_hotkey": observation.owner_hotkey,
        "tempo": observation.tempo,
        "mechanism": observation.mechanism,
        "hyperparameters": hyperparameter_document(observation.spec_version, observation.hyperparameters),
    }
    for field_name, new_value in fields.items():
        previous = session.scalars(
            select(SubnetMetadataHistory)
            .where(
                SubnetMetadataHistory.lifecycle_id == lifecycle.id,
                SubnetMetadataHistory.field_name == field_name,
            )
            .order_by(SubnetMetadataHistory.block_number.desc())
        ).first()
        if previous is not None and previous.new_value == new_value:
            continue
        session.add(
            SubnetMetadataHistory(
                lifecycle_id=lifecycle.id,
                block_number=height,
                field_name=field_name,
                old_value=None if previous is None else previous.new_value,
                new_value=new_value,
            )
        )


def _upsert_projection(session: Session, lifecycle: SubnetLifecycle, observation: SubnetObservation, height: int) -> None:
    row = session.get(Subnet, observation.netuid)
    if row is None:
        row = Subnet(
            netuid=observation.netuid,
            lifecycle_id=lifecycle.id,
            market_kind=lifecycle.market_kind,
            as_of_block=height,
        )
        session.add(row)
    row.lifecycle_id = lifecycle.id
    row.name = observation.name
    row.symbol = observation.symbol
    row.market_kind = lifecycle.market_kind
    row.tempo = observation.tempo
    row.neuron_count = observation.neuron_count
    row.as_of_block = height


def _upsert_snapshot(session: Session, lifecycle: SubnetLifecycle, observation: SubnetObservation, height: int) -> None:
    row = session.get(SubnetSnapshot, (height, lifecycle.id))
    if row is None:
        row = SubnetSnapshot(
            block_number=height,
            lifecycle_id=lifecycle.id,
            spec_version=observation.spec_version,
        )
        session.add(row)
    row.neuron_count = observation.neuron_count
    row.tempo = observation.tempo
    row.burn_rao = None if observation.burn_rao is None else Decimal(observation.burn_rao)
    row.spec_version = observation.spec_version


def _netuid(key: object) -> int:
    if isinstance(key, (list, tuple)):
        return int(key[0])
    return int(key)


def _pairs(rows: list) -> list[tuple[int, object]]:
    return [(_netuid(key), value) for key, value in rows]


def _true_netuids(rows: list) -> list[int]:
    return sorted(netuid for netuid, added in _pairs(rows) if added is True)


def _int_map(rows: list) -> dict[int, int]:
    return {netuid: int(value) for netuid, value in _pairs(rows) if value is not None}


def _optional_int_map(rows: list) -> dict[int, int]:
    return _int_map(rows)


def _text_map(rows: list) -> dict[int, str]:
    decoded: dict[int, str] = {}
    for netuid, value in _pairs(rows):
        text = decode_chain_text(value)
        if text is not None:
            decoded[netuid] = text
    return decoded


def _identity_map(rows: list) -> dict[int, dict]:
    found: dict[int, dict] = {}
    for netuid, value in _pairs(rows):
        if isinstance(value, dict):
            found[netuid] = value
    return found
