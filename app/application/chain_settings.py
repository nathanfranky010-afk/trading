"""Point-in-time chain settings. Unknown values stay NULL. No chain calls."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from app.config.loader import project_root


@dataclass(frozen=True)
class SettingEntry:
    key: str
    value: str | None
    source: str
    effective_from_block: int | None
    unit: str | None = None
    denominator: int | None = None
    code_default_not_a_chain_read: str | None = None


@dataclass(frozen=True)
class SettingsVersion:
    version: str
    effective_from_block: int
    note: str
    entries_version: str


@dataclass(frozen=True)
class ChainCatalog:
    version: str
    entries: dict[str, SettingEntry]
    versions: tuple[SettingsVersion, ...]

    def entry(self, key: str) -> SettingEntry | None:
        return self.entries.get(key)

    def known(self, key: str) -> str | None:
        """The stored value, or None when the setting was not observed."""
        found = self.entries.get(key)
        if found is None:
            return None
        return found.value


def versions_covering(catalog: ChainCatalog, start_block: int, end_block: int) -> tuple[str, ...]:
    """Versions whose effective block is inside the window, plus the one in force at the start."""
    if end_block < start_block:
        raise ValueError("window")
    ordered = tuple(sorted(catalog.versions, key=lambda row: (row.effective_from_block, row.version)))
    in_force = [row.version for row in ordered if row.effective_from_block <= start_block]
    current = in_force[-1] if in_force else None
    names = [] if current is None else [current]
    for row in ordered:
        if start_block < row.effective_from_block <= end_block and row.version not in names:
            names.append(row.version)
    return tuple(names)


def spans_change(catalog: ChainCatalog, start_block: int, end_block: int) -> bool:
    return len(versions_covering(catalog, start_block, end_block)) > 1


def load_chain_catalog(path: Path | None = None) -> ChainCatalog:
    file = project_root() / "config" / "chain_settings.yaml" if path is None else path
    loaded = yaml.safe_load(file.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError("chain settings root must be a mapping")
    entries: dict[str, SettingEntry] = {}
    for raw in loaded.get("entries") or []:
        value = raw.get("value")
        entry = SettingEntry(
            key=str(raw["key"]),
            value=None if value is None else str(value),
            source=str(raw.get("source") or ""),
            effective_from_block=None if raw.get("effective_from_block") is None else int(raw["effective_from_block"]),
            unit=None if raw.get("unit") is None else str(raw["unit"]),
            denominator=None if raw.get("denominator") is None else int(raw["denominator"]),
            code_default_not_a_chain_read=(
                None
                if raw.get("code_default_not_a_chain_read") is None
                else str(raw["code_default_not_a_chain_read"])
            ),
        )
        entries[entry.key] = entry
    versions = tuple(
        SettingsVersion(
            version=str(raw["version"]),
            effective_from_block=int(raw["effective_from_block"]),
            note=str(raw.get("note") or ""),
            entries_version=str(raw.get("entries_version") or raw["version"]),
        )
        for raw in loaded.get("versions") or []
    )
    return ChainCatalog(str(loaded["version"]), entries, versions)
