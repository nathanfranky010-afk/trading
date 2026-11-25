"""Runtime profiles: one entry per spec whose decoding and fixture suite pass."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from app.blockchain.parse import StakeLeg, parse_stake_added, parse_stake_removed
from app.core.errors import RuntimeUnsupported

SPEC_NAME = "node-subtensor"


@dataclass(frozen=True)
class RuntimeProfile:
    spec_version: int
    spec_name: str
    stake_added: Callable[[list | tuple], StakeLeg]
    stake_removed: Callable[[list | tuple], StakeLeg]
    stake_formula: str
    flow_formula: str
    fixtures: str
    metadata: str


def _tuple_profile(spec: int, stake_formula: str, flow_formula: str) -> RuntimeProfile:
    return RuntimeProfile(
        spec_version=spec,
        spec_name=SPEC_NAME,
        stake_added=parse_stake_added,
        stake_removed=parse_stake_removed,
        stake_formula=stake_formula,
        flow_formula=flow_formula,
        fixtures=f"tests/fixtures/chain/spec-{spec}",
        metadata=f"tests/fixtures/chain/metadata/spec-{spec}.json",
    )


# Specs accepted after the seeded suite. A process restart reloads them from runtime_decoders.
EXTRA: dict[int, RuntimeProfile] = {}

# The metadata of specs 491 through 495 is identical for every record BTIS decodes,
# so they share the 6-field stake tuple decoder (docs/RUNTIME_COMPATIBILITY.md).
PROFILES: dict[int, RuntimeProfile] = {
    profile.spec_version: profile
    for profile in (
        _tuple_profile(491, "stake-event-spec491-v1", "capital-flow-spec491-v1"),
        _tuple_profile(492, "stake-event-spec492-v1", "capital-flow-spec492-v1"),
        _tuple_profile(493, "stake-event-spec493-v1", "capital-flow-spec493-v1"),
        _tuple_profile(494, "stake-event-spec494-v1", "capital-flow-spec494-v1"),
        _tuple_profile(495, "stake-event-spec495-v1", "capital-flow-spec495-v1"),
    )
}


def bind_compatible(spec_version: int) -> RuntimeProfile:
    """Remember a spec whose read set matched the seeded decoder. The functions stay the seeded ones."""
    profile = PROFILES.get(spec_version)
    if profile is not None:
        return profile
    profile = _tuple_profile(spec_version, "stake-tuple-v1", "capital-flow-tuple-v1")
    EXTRA[spec_version] = profile
    return profile


def runtime_profile(spec_version: int | None, spec_name: str = SPEC_NAME) -> RuntimeProfile:
    profile = None if spec_version is None else PROFILES.get(spec_version) or EXTRA.get(spec_version)
    if profile is None:
        raise RuntimeUnsupported(
            f"spec {spec_version} has no passing parser suite; supported specs: "
            + ", ".join(str(item) for item in sorted(PROFILES))
        )
    if spec_name != profile.spec_name:
        raise RuntimeUnsupported(f"spec name {spec_name!r} is not {profile.spec_name!r}")
    return profile
