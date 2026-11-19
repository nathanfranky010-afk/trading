"""Copy the three per-block emission fields. The dynamic `emission` value is ignored."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EmissionCopy:
    tao_in_emission_rao: int | None
    alpha_in_emission_rao: int | None
    alpha_out_emission_rao: int | None
    pending_alpha_emission_rao: int | None
    pending_root_emission_rao: int | None


def copy_emissions(dynamic_info: dict) -> EmissionCopy:
    return EmissionCopy(
        tao_in_emission_rao=_int_or_none(dynamic_info.get("tao_in_emission")),
        alpha_in_emission_rao=_int_or_none(dynamic_info.get("alpha_in_emission")),
        alpha_out_emission_rao=_int_or_none(dynamic_info.get("alpha_out_emission")),
        pending_alpha_emission_rao=_int_or_none(dynamic_info.get("pending_alpha_emission")),
        pending_root_emission_rao=_int_or_none(dynamic_info.get("pending_root_emission")),
    )


def _int_or_none(value: object) -> int | None:
    if value is None:
        return None
    return int(value)
