"""BTBS manifest. The file names the same code and does not claim a profit."""

from __future__ import annotations

import json
from pathlib import Path

STATEMENT = "Not a profitability claim. Not a production approval. Portfolio accounting stays in BTBS."


def write_manifest(directory: Path) -> dict[str, object]:
    payload = {
        "baselines": ["hold_tao", "buy_and_hold", "momentum"],
        "clock": "injected",
        "execution_enabled": False,
        "future_rows": "excluded",
        "statement": STATEMENT,
        "validation_status": "UNVALIDATED",
    }
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "manifest.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload
