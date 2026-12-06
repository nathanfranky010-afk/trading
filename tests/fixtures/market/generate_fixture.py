"""Deterministic synthetic market fixture. Seed 20261206. Not a warehouse extract.

Run from the repo root: python tests/fixtures/market/generate_fixture.py
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from app.analytics.scoring import FACTORS, SCORE_VERSION

SEED = 20261206
RAO = 1_000_000_000
PIN = 8200
NETWORK = "finney"
LOOKBACK_BUCKETS = 288
BLOCKS_PER_BUCKET = 25
REFERENCE = RAO
WEIGHTS = {
    "capital_flow": 25,
    "price_momentum": 20,
    "whale_behavior": 15,
    "trading_volume": 15,
    "liquidity": 10,
    "subnet_fundamentals": 10,
    "market_regime": 5,
}
ROOT = Path(__file__).resolve().parent


def build_fixture() -> dict:
    lifecycles = _lifecycles()
    rows = _score_rows(PIN)
    _assign(rows)
    components = _components(rows)
    publications = [
        _publication(PIN, "hash-8200", rows, components),
        _publication(8100, "hash-8100", _retarget(rows, 8100), _retarget_parts(components, 8100)),
        _score_placeholder(9100),
        *[_score_placeholder(block) for block in (8400, 8500, 8600, 8700)],
    ]
    return {
        "blocks_per_bucket": BLOCKS_PER_BUCKET,
        "blocks": _blocks(),
        "cases": _cases(),
        "dataset_revision": "synthetic-market-v1",
        "dissolution": {
            "end_block": 9000,
            "end_reason": "deregistered",
            "holder_alpha_rao": RAO,
            "label": "known",
            "lifecycle_id": 3,
            "other_alpha_rao": RAO,
            "payout_rao": 2_500_000_000,
            "pool_tao_rao": 10 * RAO,
            "protocol_alpha_rao": 2 * RAO,
        },
        "flows": [
            {"as_of_block": PIN, "lifecycle_id": 10, "net_stake_rao": str(5 * RAO), "window": "24h"},
        ],
        "gaps": [{"end": 200, "note": "synthetic hole outside the ready lookback", "start": 100}],
        "label": "synthetic",
        "lifecycles": lifecycles,
        "lookback_buckets": LOOKBACK_BUCKETS,
        "network": NETWORK,
        "pools": _pools(),
        "publication_meta": {
            "chain_settings_version": "chain-settings-v1",
            "config_version": "research-snapshot-v1",
            "dataset_revision": "synthetic-market-v1",
            "published_at": "2026-12-06T15:00:00+00:00",
            "rule_version": SCORE_VERSION,
            "watermarks": {
                "candle_block": PIN,
                "correlation_block": PIN,
                "flow_block": PIN,
                "regime_block": PIN,
                "whale_block": PIN,
            },
        },
        "publications": publications,
        "quality_issues": [{"block_number": 8000, "closed": False, "code": "stale_factor", "lifecycle_id": 17}],
        "quotes": _quotes(),
        "seed": SEED,
        "score_version": SCORE_VERSION,
        "signals": [{"action": "BUY", "block_number": PIN, "lifecycle_id": 10}],
        "snapshots": _snapshots(),
        "spot_bars": _bars(),
        "tao_usd": [
            {"block_number": 7000, "price": "300"},
            {"block_number": PIN, "price": "330"},
        ],
        "whales": [{"block_number": PIN, "lifecycle_id": 10, "tao_rao": str(1000 * RAO)}],
    }


def write_fixture(directory: Path | None = None) -> dict:
    folder = ROOT if directory is None else directory
    payload = build_fixture()
    text = json.dumps(payload, sort_keys=True, indent=2) + "\n"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    (folder / "snapshot.json").write_text(text, encoding="utf-8")
    manifest = {
        "checksum_sha256": digest,
        "dataset_revision": payload["dataset_revision"],
        "label": "synthetic",
        "lookback_buckets": LOOKBACK_BUCKETS,
        "seed": SEED,
        "shortlist": [10, 11, 12],
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return manifest


def _lifecycles() -> list[dict]:
    rows = [
        _life(1, 0, "root", 1000, None, None),
        _life(2, 2, "alpha_amm", 1000, 5000, "deregistered"),
        _life(3, 7, "alpha_amm", 1000, 9000, "deregistered"),
        _life(4, 7, "alpha_amm", 9050, None, None),
        _life(5, 5, "alpha_amm", 4000, None, None),
    ]
    for lifecycle_id in range(6, 141):
        rows.append(_life(lifecycle_id, lifecycle_id, "alpha_amm", 1000, None, None))
    rows[14] = _life(15, 15, "alpha_amm", 4000, None, None)
    return rows


def _life(lifecycle_id: int, netuid: int, kind: str, first_seen: int, ended: int | None, reason: str | None) -> dict:
    return {
        "end_reason": reason,
        "ended_block": ended,
        "first_seen_block": first_seen,
        "lifecycle_id": lifecycle_id,
        "market_kind": kind,
        "netuid": netuid,
    }


def _score_rows(block: int) -> list[dict]:
    excluded = set(range(19, 29))
    unscored = set(range(29, 39))
    rows = []
    for lifecycle_id in range(3, 141):
        if lifecycle_id == 4 or lifecycle_id in unscored:
            continue
        if lifecycle_id in excluded:
            score = None
            reason = "missing:liquidity"
        elif lifecycle_id == 16:
            score = "99"
            reason = None
        elif lifecycle_id == 10:
            score = "95"
            reason = None
        elif lifecycle_id == 11:
            score = "90"
            reason = None
        elif lifecycle_id in {12, 13}:
            score = "80"
            reason = None
        else:
            score = "40"
            reason = None
        rows.append(
            {
                "as_of_block": block,
                "coverage": {"missing": [] if score is not None else ["liquidity"], "present": list(FACTORS)},
                "excluded_reason": reason,
                "lifecycle_id": lifecycle_id,
                "rank": None,
                "score": score,
                "score_version": SCORE_VERSION,
            }
        )
    return rows


def _assign(rows: list[dict]) -> None:
    ranked = sorted(
        (row for row in rows if row["score"] is not None),
        key=lambda row: (-Decimal(row["score"]), int(row["lifecycle_id"])),
    )
    for index, row in enumerate(ranked, start=1):
        row["rank"] = index
    for row in rows:
        if row["score"] is None:
            row["rank"] = None


def _components(rows: list[dict]) -> list[dict]:
    parts = []
    for row in rows:
        for name in FACTORS:
            score = None if row["score"] is None and name == "liquidity" else "50"
            weight = WEIGHTS[name]
            contribution = None if score is None else format(Decimal(weight) * Decimal(score) / Decimal(100), "f")
            parts.append(
                {
                    "as_of_block": row["as_of_block"],
                    "contribution": contribution,
                    "evidence": {"raw": "1" if score is not None else None, "source": "synthetic"},
                    "factor": name,
                    "factor_score": score,
                    "lifecycle_id": row["lifecycle_id"],
                    "score_version": SCORE_VERSION,
                    "weight_pct": str(weight),
                }
            )
    return parts


def _retarget(rows: list[dict], block: int) -> list[dict]:
    copied = []
    for row in rows:
        item = dict(row)
        item["as_of_block"] = block
        copied.append(item)
    return copied


def _retarget_parts(parts: list[dict], block: int) -> list[dict]:
    copied = []
    for row in parts:
        item = dict(row)
        item["as_of_block"] = block
        copied.append(item)
    return copied


def _score_placeholder(block: int) -> dict:
    row = {
        "as_of_block": block,
        "coverage": {"missing": ["liquidity"], "present": []},
        "excluded_reason": "missing:liquidity",
        "lifecycle_id": 3,
        "rank": None,
        "score": None,
        "score_version": SCORE_VERSION,
    }
    return _publication(block, f"hash-{block}", [row], _components([row]))


def _publication(block: int, block_hash: str, rows: list[dict], components: list[dict]) -> dict:
    return {
        "block_hash": block_hash,
        "block_number": block,
        "components": components,
        "network": NETWORK,
        "rows": rows,
        "score_version": SCORE_VERSION,
    }


def _pools() -> list[dict]:
    rows = []
    for block, reserve_scale in ((PIN, None), (8100, 1)):
        for lifecycle_id in range(1, 141):
            reserve = 200 * RAO
            spot: int | None = 50 * RAO
            if lifecycle_id == 14:
                reserve = RAO
            elif lifecycle_id == 6:
                reserve = 100 * RAO
            elif lifecycle_id == 7:
                reserve = 100_000 * RAO
            elif lifecycle_id == 10:
                spot = 5 * RAO
            elif lifecycle_id == 8:
                spot = 0
            elif lifecycle_id == 9:
                spot = None
            elif lifecycle_id == 18:
                spot = 1
            elif lifecycle_id == 46:
                reserve = 40 * RAO
            if reserve_scale is not None:
                reserve = reserve_scale
            rows.append(
                {
                    "alpha_reserve_rao": 1_000 * RAO,
                    "block_number": block,
                    "lifecycle_id": lifecycle_id,
                    "spot_price_rao": spot,
                    "tao_reserve_rao": reserve,
                }
            )
    rows.append(
        {
            "alpha_reserve_rao": 1_000 * RAO,
            "block_number": 8300,
            "lifecycle_id": 10,
            "spot_price_rao": 9 * RAO,
            "tao_reserve_rao": 200 * RAO,
        }
    )
    for block in (PIN + 1, PIN + 5, 8501, 8801):
        rows.append(_pool(10, block, 200 * RAO, 5 * RAO))
    rows.append(_pool(12, PIN + 1, 200 * RAO, int(Decimal(50 * RAO) * Decimal("1.05"))))
    rows.append(_pool(6, PIN + 1, 100 * RAO, 50 * RAO))
    rows.append(_pool(7, PIN + 1, 100_000 * RAO, 50 * RAO))
    rows.append(_pool(11, PIN + 1, 200 * RAO, 50 * RAO))
    return rows


def _pool(lifecycle_id: int, block: int, reserve: int, spot: int | None) -> dict:
    return {
        "alpha_reserve_rao": 1_000 * RAO,
        "block_number": block,
        "lifecycle_id": lifecycle_id,
        "spot_price_rao": spot,
        "tao_reserve_rao": reserve,
    }


def _quotes() -> list[dict]:
    rows = []
    ranked_ids = [lifecycle_id for lifecycle_id in range(3, 141) if lifecycle_id not in set(range(19, 39)) | {4, 44}]
    for lifecycle_id in ranked_ids:
        slippage = int(Decimal("0.06") * REFERENCE) if lifecycle_id == 16 else REFERENCE // 1000
        rows.extend(_pair(lifecycle_id, PIN, REFERENCE, slippage))
    for lifecycle_id in (6, 7, 10, 11, 12):
        for size_tao in (10, 100, 1000):
            size = size_tao * RAO
            for block in (PIN, PIN + 1, PIN + 5, 8500, 8501, 8800, 8801):
                rows.extend(_pair(lifecycle_id, block, size, size // 1000))
        for block in (PIN + 1, PIN + 5, 8500, 8501, 8800, 8801):
            rows.extend(_pair(lifecycle_id, block, REFERENCE, REFERENCE // 1000))
    rows = [row for row in rows if not (row["lifecycle_id"] == 47 and row["direction"] == "alpha_to_tao")]
    for row in rows:
        if row["lifecycle_id"] == 48:
            row["slippage_rao"] = None
        elif row["lifecycle_id"] == 49:
            row["slippage_rao"] = 0
    slip = REFERENCE // 1000
    fee = max((REFERENCE + 5) // 65535, 1)
    for lifecycle_id in (10, 11):
        for block in (PIN + 1, PIN + 5, 8500, 8501, 8800, 8801):
            for bump in (1, 5):
                rows.append(_quote(lifecycle_id, block, "alpha_to_tao", REFERENCE + bump, REFERENCE - slip, fee, slip))
    return rows


def _pair(lifecycle_id: int, block: int, size: int, slippage: int) -> list[dict]:
    fee = max(size // 65535, 1)
    alpha_out = size + (block - PIN)
    tao_back = size - slippage
    return [
        _quote(lifecycle_id, block, "tao_to_alpha", size, alpha_out, fee, slippage),
        _quote(lifecycle_id, block, "alpha_to_tao", size, tao_back, fee, slippage),
        _quote(lifecycle_id, block, "alpha_to_tao", alpha_out, tao_back, fee, slippage),
    ]


def _quote(lifecycle_id: int, block: int, direction: str, size: int, output: int, fee: int, slippage: int | None) -> dict:
    return {
        "block_number": block,
        "direction": direction,
        "fee_rao": fee,
        "lifecycle_id": lifecycle_id,
        "output_rao": output,
        "size_rao": size,
        "slippage_rao": slippage,
    }


def _bars() -> list[dict]:
    rows = []
    spot = 5 * RAO
    for block in range(PIN, 8801, BLOCKS_PER_BUCKET):
        close = int(Decimal(spot) * Decimal("0.94")) if block == 8500 else spot
        rows.append({"block_number": block, "close_rao": close, "lifecycle_id": 10})
    return rows


def _blocks() -> list[dict]:
    numbers = [8100, 8200, 8201, 8205, 8300, 8400, 8500, 8501, 8600, 8700, 8800, 8801, 9000, 9050, 9100]
    return [
        {
            "block_hash": f"hash-{number}",
            "block_time": "2026-06-01T00:00:00+00:00",
            "number": number,
        }
        for number in numbers
    ]


def _snapshots() -> list[dict]:
    def row(block: int, *, runtime: bool = True, warmup: int = LOOKBACK_BUCKETS, stale: bool = False) -> dict:
        return {
            "block_number": block,
            "runtime_supported": runtime,
            "warmup_buckets": warmup,
            "watermark_stale": stale,
        }

    return [
        row(8100),
        row(8200),
        row(8400, runtime=False),
        row(8500, stale=True),
        row(8600, warmup=10),
        row(8700, runtime=False, warmup=10),
        row(9100),
    ]


def _cases() -> dict:
    return {
        "below_min_age": 15,
        "below_min_reserve": 14,
        "data_quality": 17,
        "deregistration_risk": 18,
        "inactive": 2,
        "large_pool": 7,
        "missing_impact": 44,
        "missing_spot": 9,
        "observed_zero": 8,
        "registered_mid_window": 5,
        "reused_netuid": 4,
        "root": 1,
        "round_trip_impact": 16,
        "score_excluded": [19, 28],
        "survives_pin": 3,
        "thin_pool": 6,
        "tie": [12, 13],
        "top": [10, 11, 12],
        "unscored": [29, 38],
    }


if __name__ == "__main__":
    written = write_fixture()
    print(json.dumps(written, sort_keys=True))
