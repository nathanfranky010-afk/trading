"""Point-in-time score export. Rows after the cutoff are left out."""

from __future__ import annotations

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import OpportunityScore, ScoreComponent

STATEMENT = "Research priorities. Not trading instructions. Not a profitability claim."
SCORE_COLUMNS = (
    "lifecycle_id",
    "as_of_block",
    "score_version",
    "score",
    "excluded_reason",
    "rank",
    "coverage",
)
COMPONENT_COLUMNS = (
    "lifecycle_id",
    "as_of_block",
    "score_version",
    "factor",
    "weight_pct",
    "factor_score",
    "contribution",
)


def export_scores(session: Session, directory: Path, as_of_block: int) -> dict[str, object]:
    """Write CSV, Parquet, and a manifest for scores at or before `as_of_block`."""
    directory.mkdir(parents=True, exist_ok=True)
    scores = [
        _score_row(row)
        for row in session.scalars(
            select(OpportunityScore)
            .where(OpportunityScore.as_of_block <= as_of_block)
            .order_by(OpportunityScore.lifecycle_id, OpportunityScore.as_of_block, OpportunityScore.score_version)
        ).all()
    ]
    components = [
        _component_row(row)
        for row in session.scalars(
            select(ScoreComponent)
            .where(ScoreComponent.as_of_block <= as_of_block)
            .order_by(
                ScoreComponent.lifecycle_id,
                ScoreComponent.as_of_block,
                ScoreComponent.score_version,
                ScoreComponent.factor,
            )
        ).all()
    ]
    score_files = _write(directory, "opportunity_scores", SCORE_COLUMNS, scores)
    component_files = _write(directory, "score_components", COMPONENT_COLUMNS, components)
    manifest = {
        "as_of_block": as_of_block,
        "statement": STATEMENT,
        "coverage": {
            "source": "opportunity_scores",
            "included_through_block": as_of_block,
            "score_rows": len(scores),
            "component_rows": len(components),
            "max_as_of_block": max((int(row["as_of_block"]) for row in scores), default=None),
        },
        "files": {"opportunity_scores": score_files, "score_components": component_files},
    }
    path = directory / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest["manifest_sha256"] = _sha256(path)
    return manifest


def _write(directory: Path, name: str, columns: tuple[str, ...], rows: list[dict[str, str]]) -> dict[str, object]:
    csv_path = directory / f"{name}.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    table = pa.table({column: [row[column] for row in rows] for column in columns})
    parquet_path = directory / f"{name}.parquet"
    pq.write_table(table, parquet_path)
    return {
        "rows": len(rows),
        "csv_sha256": _sha256(csv_path),
        "parquet_sha256": _sha256(parquet_path),
    }


def _score_row(row: OpportunityScore) -> dict[str, str]:
    return {
        "lifecycle_id": str(row.lifecycle_id),
        "as_of_block": str(row.as_of_block),
        "score_version": row.score_version,
        "score": _text(row.score),
        "excluded_reason": _text(row.excluded_reason),
        "rank": _text(row.rank),
        "coverage": json.dumps(row.coverage, sort_keys=True) if row.coverage is not None else "",
    }


def _component_row(row: ScoreComponent) -> dict[str, str]:
    return {
        "lifecycle_id": str(row.lifecycle_id),
        "as_of_block": str(row.as_of_block),
        "score_version": row.score_version,
        "factor": row.factor,
        "weight_pct": _text(row.weight_pct),
        "factor_score": _text(row.factor_score),
        "contribution": _text(row.contribution),
    }


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
