"""Specs whose typed parsers have a passing fixture suite."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.errors import RuntimeUnsupported

SUPPORTED_SPECS = frozenset({491, 492})


@dataclass(frozen=True)
class SpecStatus:
    spec_version: int
    supported: bool


def spec_status(spec_version: int) -> SpecStatus:
    return SpecStatus(spec_version, spec_version in SUPPORTED_SPECS)


def require_supported(spec_version: int) -> None:
    status = spec_status(spec_version)
    if not status.supported:
        raise RuntimeUnsupported(
            f"spec {spec_version} has no passing parser suite; supported specs: "
            + ", ".join(str(item) for item in sorted(SUPPORTED_SPECS))
        )
