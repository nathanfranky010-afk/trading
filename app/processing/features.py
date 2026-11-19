"""Point-in-time features. Undefined indicator formulas stay NULL."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd

from app.core.errors import QualityError
from app.processing.anomalies import percent_change

FEATURE_VERSION = "features-spec491-v1"
UNDEFINED = ("ema", "rsi", "macd", "bollinger_mid", "bollinger_upper", "bollinger_lower", "atr")


@dataclass(frozen=True)
class ClosePoint:
    block_number: int
    close_rao: int


@dataclass(frozen=True)
class FeatureView:
    as_of_block: int
    source_max_block: int
    close_rao: int | None
    simple_return: Decimal | None
    sma: Decimal | None
    vwap: Decimal | None
    quality_flags: tuple[str, ...]


def sma(values: list[int], length: int) -> Decimal | None:
    """Arithmetic mean of the last `length` closes. NULL until that many exist."""
    if length < 1 or len(values) < length:
        return None
    window = values[-length:]
    return sum(Decimal(value) for value in window) / Decimal(length)


def vwap(numerator_rao: int | None, denominator_rao: int | None) -> Decimal | None:
    """Execution VWAP. NULL when there is no execution alpha."""
    if numerator_rao is None or denominator_rao is None or denominator_rao == 0:
        return None
    return Decimal(numerator_rao) / Decimal(denominator_rao)


def feature_view(
    closes: list[ClosePoint],
    *,
    as_of_block: int,
    sma_length: int,
    vwap_numerator_rao: int | None = None,
    vwap_denominator_rao: int | None = None,
) -> FeatureView:
    """Use only closes at or before `as_of_block`."""
    usable = [point for point in closes if point.block_number <= as_of_block]
    prices = [point.close_rao for point in usable]
    change = None
    if len(prices) >= 2:
        change = percent_change(Decimal(prices[-1]), Decimal(prices[-2]))
    flags = [f"{name}_undefined" for name in UNDEFINED]
    if vwap_numerator_rao is None or vwap_denominator_rao is None:
        flags.append("vwap_without_executions")
    return FeatureView(
        as_of_block=as_of_block,
        source_max_block=as_of_block if not usable else max(point.block_number for point in usable),
        close_rao=None if not prices else prices[-1],
        simple_return=change,
        sma=sma(prices, sma_length),
        vwap=vwap(vwap_numerator_rao, vwap_denominator_rao),
        quality_flags=tuple(flags),
    )


def export_features(
    rows: list[dict],
    directory: Path,
    *,
    max_as_of: int,
) -> Path:
    """Write CSV, Parquet, and a manifest. A newer `as_of_block` is rejected."""
    directory.mkdir(parents=True, exist_ok=True)
    _reject_newer(rows, max_as_of)
    frame = pd.DataFrame(rows)
    csv_path = directory / "features.csv"
    parquet_path = directory / "features.parquet"
    frame.to_csv(csv_path, index=False)
    frame.to_parquet(parquet_path, index=False)
    manifest = {
        "schema_version": FEATURE_VERSION,
        "row_count": len(rows),
        "max_as_of": max_as_of,
        "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        "files": ["features.csv", "features.parquet"],
    }
    path = directory / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def load_feature_export(directory: Path) -> pd.DataFrame:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    csv_path = directory / "features.csv"
    digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    if digest != manifest["sha256"]:
        raise QualityError("feature export checksum does not match the manifest")
    frame = pd.read_csv(csv_path)
    if len(frame) != manifest["row_count"]:
        raise QualityError("feature export row count does not match the manifest")
    rows = frame.to_dict(orient="records")
    _reject_newer(rows, int(manifest["max_as_of"]))
    parquet = pd.read_parquet(directory / "features.parquet")
    if len(parquet) != len(frame):
        raise QualityError("feature parquet row count does not match the csv")
    return frame


def _reject_newer(rows: list[dict], max_as_of: int) -> None:
    for row in rows:
        if int(row["as_of_block"]) > max_as_of:
            raise QualityError(
                f"feature as_of_block {row['as_of_block']} is above the manifest maximum {max_as_of}"
            )


def view_row(view: FeatureView, *, lifecycle_id: int, ended_block: int | None, bucket_start: datetime) -> dict:
    payload = asdict(view)
    payload["lifecycle_id"] = lifecycle_id
    payload["ended_block"] = ended_block
    payload["bucket_start"] = bucket_start.isoformat()
    payload["feature_version"] = FEATURE_VERSION
    payload["quality_flags"] = list(view.quality_flags)
    for name in UNDEFINED:
        payload[name] = None
    return payload
