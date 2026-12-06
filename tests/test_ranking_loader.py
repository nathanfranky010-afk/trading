"""Warehouse slots from sealed publications. An empty table is INSUFFICIENT."""

from __future__ import annotations

import json

from app.application.score_publication import payload_checksum
from app.backtesting.ranking_edge import RankingConfig, TrialRegistry, format_decision, run_ranking
from app.backtesting.ranking_loader import SealedPublication, StoredMark, StoredUsd, slots_from_warehouse

H = 600


def _payload(block: int, scores: dict[int, str]) -> str:
    rows = [
        {
            "as_of_block": block,
            "coverage": None,
            "excluded_reason": None,
            "lifecycle_id": name,
            "rank": index,
            "score": score,
            "score_version": "btas-score-pctrank-v1",
        }
        for index, (name, score) in enumerate(scores.items(), start=1)
    ]
    return json.dumps({"components": [], "rows": rows}, sort_keys=True, separators=(",", ":"))


def test_no_publications_are_insufficient() -> None:
    slots = slots_from_warehouse((), ())
    report = run_ranking(slots, RankingConfig(draws=5), TrialRegistry())
    assert report["decision"] == "INSUFFICIENT"
    assert report["because"] == "min_slots"
    assert "INSUFFICIENT" in format_decision(report, 0)
    assert "min_slots" in format_decision(report, 0)


def test_loader_uses_the_sealed_score_and_a_later_price() -> None:
    scores = {index: str(index * 10) for index in range(1, 9)}
    blocks = [10_000 + index * H for index in range(2)]
    publications = []
    marks = []
    for block in blocks:
        payload = _payload(block, scores)
        publications.append(SealedPublication(block, 1, payload, payload_checksum(payload)))
        for name in scores:
            marks.append(StoredMark(name, block, 1_000_000_000 + name, 100))
            marks.append(StoredMark(name, block + H, 1_100_000_000 + name, 100))
            marks.append(StoredMark(name, block - 10, 1, 1))
    slots = slots_from_warehouse(tuple(publications), tuple(marks), (StoredUsd(blocks[0], "100"), StoredUsd(blocks[0] - H, "90")), RankingConfig())
    assert len(slots) == 2
    assert slots[0].scores[1] == "10"
    assert slots[0].net_after_cost[1] > 0
    assert slots[0].score_as_of[1] == slots[0].block
    changed = list(marks)
    changed.append(StoredMark(1, blocks[0] + H, 5_000_000_000, 100))
    # The earliest mark at or after the horizon is kept, so a second later print does not replace it.
    again = slots_from_warehouse(tuple(publications), tuple(changed), (), RankingConfig())
    assert again[0].net_after_cost[1] == slots[0].net_after_cost[1]


def test_a_bad_checksum_is_skipped_and_a_short_sample_is_insufficient() -> None:
    payload = _payload(100, {1: "10"})
    bad = SealedPublication(100, 1, payload, "0" * 64)
    assert slots_from_warehouse((bad,), ()) == ()
    scores = {index: str(index) for index in range(1, 9)}
    payload = _payload(1000, scores)
    one = SealedPublication(1000, 1, payload, payload_checksum(payload))
    marks = tuple(StoredMark(name, 1000, 100, 100) for name in scores)
    slots = slots_from_warehouse((one,), marks, (), RankingConfig())
    report = run_ranking(slots, RankingConfig(draws=5), TrialRegistry())
    assert report["decision"] == "INSUFFICIENT"
    assert report["because"] == "min_slots"


def test_database_name_btis_is_refused() -> None:
    from app.database.research_guard import assert_migration_database

    try:
        assert_migration_database("btis")
    except RuntimeError as exc:
        assert "btis" in str(exc)
    else:
        raise AssertionError("btis")
