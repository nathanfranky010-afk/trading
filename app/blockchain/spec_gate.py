"""Specs whose typed parsers have a passing fixture suite."""

from __future__ import annotations

from dataclasses import dataclass

from app.blockchain.runtimes import PROFILES, runtime_profile

SUPPORTED_SPECS = frozenset(PROFILES)


@dataclass(frozen=True)
class SpecStatus:
    spec_version: int
    supported: bool


def spec_status(spec_version: int) -> SpecStatus:
    return SpecStatus(spec_version, spec_version in SUPPORTED_SPECS)


def require_supported(spec_version: int) -> None:
    runtime_profile(spec_version)
