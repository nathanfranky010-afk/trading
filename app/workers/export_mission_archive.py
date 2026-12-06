"""Export Mission 21, 24, and 25 recorder rows. Never opens a database named btis."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.backtesting.mission_retirement import EXCLUSIVE_TABLES
from app.database.research_guard import assert_migration_database


def export_archive(url: str, directory: Path) -> dict:
    name = make_url(url).database
    assert_migration_database(None if name is None else str(name))
    directory.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url)
    tables: dict[str, dict] = {}
    try:
        with engine.connect() as connection:
            for table in EXCLUSIVE_TABLES:
                present = connection.execute(
                    text("SELECT to_regclass(:qualified)"),
                    {"qualified": f"btbs.{table}"},
                ).scalar()
                if present is None:
                    tables[table] = {"file": None, "rows": 0, "sha256": None, "skipped": "absent", "label": "historical"}
                    continue
                rows = connection.execute(text(f"SELECT * FROM btbs.{table}")).mappings().all()
                if not rows:
                    tables[table] = {"file": None, "rows": 0, "sha256": None, "skipped": "empty", "label": "historical"}
                    continue
                path = directory / f"{table}.csv"
                fieldnames = list(rows[0].keys())
                with path.open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fieldnames)
                    writer.writeheader()
                    for row in rows:
                        writer.writerow({key: "" if value is None else value for key, value in row.items()})
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                tables[table] = {
                    "file": path.name,
                    "rows": len(rows),
                    "sha256": digest,
                    "skipped": None,
                    "label": "historical",
                }
    finally:
        engine.dispose()
    manifest = {"label": "historical", "tables": tables}
    target = directory / "manifest.json"
    target.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: python -m app.workers.export_mission_archive DATABASE_URL DIRECTORY", file=sys.stderr)
        return 2
    export_archive(sys.argv[1], Path(sys.argv[2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
