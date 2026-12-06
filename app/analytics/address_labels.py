"""Tag a transfer from a local label list. Labels do not change a score or a fill."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class AddressLabel:
    address: str
    owner: str
    role: str


def load_labels(path: Path) -> dict[str, AddressLabel]:
    """Read address, owner, and role. An empty file is a valid list."""
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    labels: dict[str, AddressLabel] = {}
    for row in payload.get("labels") or []:
        label = AddressLabel(str(row["address"]), str(row["owner"]), str(row["role"]))
        if label.role not in {"hot", "cold"}:
            raise ValueError(f"unknown role {label.role}")
        labels[label.address] = label
    return labels


def tag_transfer(labels: dict[str, AddressLabel], source: str, dest: str) -> str:
    """internal_cold when both sides share an owner, else exchange or unknown."""
    left = labels.get(source)
    right = labels.get(dest)
    if left is not None and right is not None and left.owner == right.owner:
        return "internal_cold"
    if left is not None or right is not None:
        return "exchange"
    return "unknown"
