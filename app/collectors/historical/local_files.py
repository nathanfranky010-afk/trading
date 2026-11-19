"""Local dataset loader. A file is accepted only when its manifest matches the bytes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.core.errors import QualityError

_REQUIRED = ("schema_version", "sha256", "start", "end", "source", "file")


def load_local_dataset(directory: Path) -> dict:
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise QualityError("local dataset is missing manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    missing = [key for key in _REQUIRED if key not in manifest]
    if missing:
        raise QualityError(f"local dataset manifest missing {', '.join(missing)}")
    body_path = directory / str(manifest["file"])
    if not body_path.is_file():
        raise QualityError(f"local dataset file {manifest['file']} is missing")
    digest = hashlib.sha256(body_path.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise QualityError("local dataset checksum does not match the manifest")
    return {
        "schema_version": manifest["schema_version"],
        "sha256": digest,
        "start": manifest["start"],
        "end": manifest["end"],
        "source": manifest["source"],
        "body": json.loads(body_path.read_text(encoding="utf-8")),
    }
