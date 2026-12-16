"""Accept a new spec when its read set matches spec 495. No decoder is generated."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.blockchain.runtimes import EXTRA, PROFILES, SPEC_NAME, bind_compatible, runtime_profile
from app.config.loader import project_root
from app.core.errors import ChainUnavailable
from app.database.models import RuntimeDecoder

DECODER_ID = "stake-tuple-v1"
BASELINE_SPEC = 495
REQUIRED_INFO = (
    "tao_in",
    "alpha_in",
    "alpha_out",
    "tao_in_emission",
    "alpha_in_emission",
    "alpha_out_emission",
    "pending_alpha_emission",
    "pending_root_emission",
)
READ_EVENTS = {
    "SubtensorModule.StakeAdded",
    "SubtensorModule.StakeRemoved",
    "SubtensorModule.StakeTransferred",
    "SubtensorModule.StakeMoved",
    "SubtensorModule.StakeSwapped",
    "SubtensorModule.StakeAndHotkeyTransferred",
    "Balances.Transfer",
    "TransactionPayment.TransactionFeePaid",
    "System.ExtrinsicSuccess",
    "System.ExtrinsicFailed",
    "System.CodeUpdated",
}
READ_STORAGE = {
    "System.Events",
    "System.LastRuntimeUpgrade",
    "Swap.FeeRate",
    "SubtensorModule.SubnetGammaPrice",
    "SubtensorModule.Burn",
    "SubtensorModule.NetworkRegisteredAt",
    "SubtensorModule.NetworksAdded",
    "SubtensorModule.SubnetMechanism",
    "SubtensorModule.SubnetOwner",
    "SubtensorModule.SubnetOwnerHotkey",
    "SubtensorModule.SubnetworkN",
    "SubtensorModule.Tempo",
    "SubtensorModule.TokenSymbol",
}
READ_APIS = {
    "SubnetInfoRuntimeApi.get_dynamic_info",
    "SubnetInfoRuntimeApi.get_all_dynamic_info",
    "SwapRuntimeApi.current_alpha_price",
    "SwapRuntimeApi.current_alpha_price_all",
    "SwapRuntimeApi.sim_swap_tao_for_alpha",
    "SwapRuntimeApi.sim_swap_alpha_for_tao",
}
_SECTIONS = (("events", READ_EVENTS), ("storage", READ_STORAGE), ("runtime_apis", READ_APIS))
_NOMINAL = {"RuntimeCall", "RuntimeEvent", "RuntimeOrigin", "OriginCaller"}


def baseline_digests() -> dict:
    path = project_root() / "tests" / "fixtures" / "chain" / "metadata" / f"spec-{BASELINE_SPEC}.json"
    return json.loads(path.read_text(encoding="utf-8"))["digests"]


def readset_changes(candidate: dict, baseline: dict | None = None) -> list[str]:
    """Names in the collector read set whose digest differs or is missing."""
    reference = baseline if baseline is not None else baseline_digests()
    changed: list[str] = []
    for section, names in _SECTIONS:
        for name in sorted(names):
            if candidate.get(section, {}).get(name) != reference.get(section, {}).get(name):
                changed.append(f"{section}:{name}")
    return changed


def readset_hash(digests: dict) -> str:
    subset = {section: {name: digests.get(section, {}).get(name) for name in sorted(names)} for section, names in _SECTIONS}
    payload = json.dumps(subset, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()[:16]


def judge(digests: dict, spec_name: str) -> str:
    """Type gate. COMPATIBLE here means the read set matches; probes still have to pass."""
    if spec_name != SPEC_NAME or readset_changes(digests):
        return "INCOMPATIBLE"
    return "COMPATIBLE"


def probes_pass(probes: dict | None) -> bool:
    """The runtime price and fee are integers, and the emission keys are present."""
    if not isinstance(probes, dict):
        return False
    if not isinstance(probes.get("price"), int) or not isinstance(probes.get("fee_rate"), int):
        return False
    info = probes.get("dynamic_info")
    return isinstance(info, dict) and all(key in info for key in REQUIRED_INFO)


def conclude(digests: dict, spec_name: str, probes: dict | None) -> str:
    """INCOMPATIBLE on a read-set change. QUARANTINED when the types match and a probe does not."""
    if judge(digests, spec_name) == "INCOMPATIBLE":
        return "INCOMPATIBLE"
    if not probes_pass(probes):
        return "QUARANTINED"
    return "COMPATIBLE"


def bind_stored_decoders(engine) -> int:
    """Bind stored COMPATIBLE decoders for this process. Live and analytics both start here."""
    from sqlalchemy.orm import Session as OrmSession

    with OrmSession(engine) as session:
        return load_compatible(session)


def refresh_stored_decoders(engine) -> int:
    """Bind stored COMPATIBLE decoders again. An already-bound spec is left as it is.

    A failure is logged and does not leave the process. The caller continues the pass.
    """
    log = logging.getLogger("btis.workers")
    try:
        return bind_stored_decoders(engine)
    except Exception as exc:
        log.warning("stored decoder bind failed: %s", type(exc).__name__)
        return 0


def load_compatible(session: Session) -> int:
    """Bind stored specs that pass the shared fingerprint rule. Seeded profiles are left as they are.

    A later call binds only specs that are not already in this process. Nothing is accepted
    unless the stored row is COMPATIBLE and the fingerprint still matches.
    """
    from sqlalchemy import select

    from app.blockchain.acceptance import decoder_accepted

    log = logging.getLogger("btis.runtime")
    bound = 0
    rows = session.scalars(select(RuntimeDecoder).where(RuntimeDecoder.status == "COMPATIBLE")).all()
    for row in rows:
        spec = row.spec_version
        if spec in PROFILES or spec in EXTRA or not decoder_accepted(session, spec):
            continue
        bind_compatible(spec)
        bound += 1
        log.info("bound stored decoder for spec %s", spec, extra={"spec_version": spec})
    return bound


def remember(
    session: Session,
    spec: int,
    spec_name: str,
    digests: dict,
    first_block: int | None,
    probes: dict | None = None,
    metadata_sha256: str | None = None,
) -> str:
    """Store one decision and bind it when it is compatible. The caller commits."""
    status = conclude(digests, spec_name, probes)
    changes = readset_changes(digests)
    if status == "COMPATIBLE":
        evidence = f"read set matches spec {BASELINE_SPEC}; probes passed; decoder {DECODER_ID}; first block {first_block}"
        bind_compatible(spec)
    elif status == "QUARANTINED":
        evidence = f"read set matches spec {BASELINE_SPEC}; probes failed; first block {first_block}"
    else:
        shown = ", ".join(changes[:8]) or "spec name"
        evidence = f"read set differs from spec {BASELINE_SPEC}; {shown}; first block {first_block}"
    existing = session.get(RuntimeDecoder, spec)
    if existing is None:
        session.add(
            RuntimeDecoder(
                spec_version=spec,
                spec_name=spec_name,
                status=status,
                decoder_id=DECODER_ID,
                readset_hash=readset_hash(digests),
                metadata_sha256=metadata_sha256,
                first_block=first_block,
                evidence=evidence,
                execution_enabled=False,
                observed_at=datetime.now(timezone.utc),
            )
        )
    else:
        existing.status = status
        existing.evidence = evidence
        existing.metadata_sha256 = metadata_sha256
        existing.observed_at = datetime.now(timezone.utc)
    session.flush()
    return status


async def maybe_accept_runtime(reader, engine, exc: BaseException) -> bool:
    """Fetch metadata after an unknown spec. A transport failure is not recorded as incompatible."""
    if not hasattr(reader, "metadata_digests"):
        return False
    spec = _number(r"spec (\d+)", exc)
    height = _number(r"block (\d+)", exc)
    if spec is None or height is None:
        return False
    try:
        runtime_profile(spec)
        return True
    except Exception:
        pass
    from sqlalchemy.orm import Session as _Session

    with _Session(engine) as session:
        existing = session.get(RuntimeDecoder, spec)
        if existing is not None:
            if existing.status == "COMPATIBLE":
                bind_compatible(spec)
                return True
            return False
    try:
        captured = await capture_metadata(reader, height)
    except ChainUnavailable:
        raise
    probes = None
    if judge(captured["digests"], SPEC_NAME) == "COMPATIBLE":
        try:
            probes = await _probes(reader, height)
        except Exception as exc:
            raise ChainUnavailable(str(exc)) from exc
    with _Session(engine) as session:
        status = remember(
            session,
            spec,
            SPEC_NAME,
            captured["digests"],
            height,
            probes,
            captured.get("metadata_sha256"),
        )
        session.commit()
    return status == "COMPATIBLE"


def _number(pattern: str, exc: BaseException) -> int | None:
    found = re.search(pattern, str(exc))
    if found is None:
        return None
    return int(found.group(1))


async def capture_metadata(reader, height: int) -> dict:
    """Return digests and the metadata hash. A failed fetch stays retryable."""
    try:
        captured = await reader.metadata_digests(height)
    except Exception as exc:
        raise ChainUnavailable(str(exc)) from exc
    if not isinstance(captured, dict) or "digests" not in captured:
        raise ChainUnavailable("metadata capture did not return digests")
    return captured


async def _probes(reader, height: int) -> dict:
    price = await reader.runtime("SwapRuntimeApi", "current_alpha_price", [1], height)
    info = await reader.runtime("SubnetInfoRuntimeApi", "get_dynamic_info", [1], height)
    fee = await reader.storage("Swap", "FeeRate", [1], height)
    return {"price": price, "dynamic_info": info if isinstance(info, dict) else {}, "fee_rate": fee}


def digests_from_capture(meta: dict) -> dict:
    """Item digests from a V15 metadata capture. Storage is hashed by its value type name."""
    summary = _summary(meta)
    return {
        section: {
            key: hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:16]
            for key, value in sorted(items.items())
        }
        for section, items in summary.items()
    }


def _render(types: dict, tid: int, seen: tuple = ()) -> str:
    item = types[tid]
    path = "::".join(item.get("path") or [])
    name = (item.get("path") or [""])[-1]
    if name in _NOMINAL or path in seen:
        return path or f"#{tid}"
    seen = seen + ((path,) if path else ())
    body_def = item["def"]
    kind = next(iter(body_def))
    body = body_def[kind]
    if kind == "primitive":
        out = body
    elif kind == "composite":
        out = "{" + ",".join(f"{field.get('name', '')}:{_render(types, field['type'], seen)}" for field in body.get("fields", [])) + "}"
    elif kind == "variant":
        out = "<" + "|".join(
            f"{variant['name']}(" + ",".join(f"{field.get('name', '')}:{_render(types, field['type'], seen)}" for field in variant.get("fields", [])) + ")"
            for variant in sorted(body.get("variants", []), key=lambda variant: variant["index"])
        ) + ">"
    elif kind == "sequence":
        out = f"Vec<{_render(types, body['type'], seen)}>"
    elif kind == "array":
        out = f"[{_render(types, body['type'], seen)};{body['len']}]"
    elif kind == "tuple":
        out = "(" + ",".join(_render(types, child, seen) for child in body) + ")"
    elif kind == "compact":
        out = f"Compact<{_render(types, body['type'], seen)}>"
    elif kind == "bitSequence":
        out = "BitSeq"
    else:
        out = json.dumps(body_def)
    return f"{path}{out}" if path else out


def _ref(types: dict, ident: object) -> object:
    if isinstance(ident, str) and ident.startswith("scale_info::"):
        return _render(types, int(ident.split("::")[1]))
    return ident


def _summary(meta: dict) -> dict:
    types = {item["id"]: item["type"] for item in meta["registry"]["types"]}
    pallets = {pallet["name"]: pallet for pallet in meta["ir"]["pallets"]}
    storage = {f"{name}.{item['name']}": item["value_type_ident"] for name, pallet in pallets.items() for item in (pallet.get("storage") or [])}
    constants = {f"{name}.{item}": None for name, pallet in pallets.items() for item in (pallet.get("constants") or [])}
    errors = {f"{name}.{item['name']}": item["index"] for name, pallet in pallets.items() for item in (pallet.get("errors") or [])}
    apis = {
        f"{api}.{method}": ([(item[0], _ref(types, item[1])) for item in spec["inputs"]], _ref(types, spec["output"]))
        for api, methods in meta["apis"].items()
        for method, spec in methods.items()
    }
    return {
        "pallets": {name: pallet["index"] for name, pallet in pallets.items()},
        "calls": _calls(types),
        "events": _events(types),
        "storage": storage,
        "constants": constants,
        "errors": errors,
        "runtime_apis": apis,
    }


def _events(types: dict) -> dict:
    outer = next(item for item in types.values() if (item.get("path") or [""])[-1] == "RuntimeEvent")
    out = {}
    for pallet in outer["def"]["variant"]["variants"]:
        inner = types[pallet["fields"][0]["type"]]
        for variant in inner["def"].get("variant", {}).get("variants", []):
            out[f"{pallet['name']}.{variant['name']}"] = [
                (field.get("name"), field.get("typeName"), _render(types, field["type"])) for field in variant.get("fields", [])
            ]
    return out


def _calls(types: dict) -> dict:
    outer = next(item for item in types.values() if (item.get("path") or [""])[-1] == "RuntimeCall")
    out = {}
    for pallet in outer["def"]["variant"]["variants"]:
        inner = types[pallet["fields"][0]["type"]]
        for variant in inner["def"].get("variant", {}).get("variants", []):
            out[f"{pallet['name']}.{variant['name']}"] = (
                variant["index"],
                [(field.get("name"), _render(types, field["type"])) for field in variant.get("fields", [])],
            )
    return out
