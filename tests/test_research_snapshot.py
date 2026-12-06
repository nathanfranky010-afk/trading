"""Pinned shortlist, append-only publications, and the synthetic fixture."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.analytics.liquidity import price_impact
from app.analytics.scoring import SCORE_VERSION, assign_ranks, score_rows
from app.analytics.publication_store import seal_stored_block
from app.application.chain_settings import load_chain_catalog, spans_change
from app.application.fixture_book import FixtureBook
from app.application.research_config import eligibility_from_settings
from app.application.research_snapshot import (
    CHECK_ORDER,
    get_candidate_evidence,
    get_snapshot_status,
    list_ranked_candidates,
    require_setting,
)
from app.application.score_publication import (
    PublicationIdentity,
    PublicationMeta,
    ScorePublicationBook,
    payload_checksum,
    row_hash,
)
from app.application.screening import Gate, WorkerFact, screen_one
from app.config.loader import load_config, project_root
from app.config.settings import ResearchSettings
from app.database.models import OpportunityScore, ScoreComponent
from app.database.research_guard import assert_migration_database
from tests.fixtures.market.generate_fixture import LOOKBACK_BUCKETS, PIN, build_fixture, write_fixture

NOW = datetime(2026, 12, 6, 16, 0, tzinfo=timezone.utc)
WEIGHTS = {
    "capital_flow": 25,
    "price_momentum": 20,
    "whale_behavior": 15,
    "trading_volume": 15,
    "liquidity": 10,
    "subnet_fundamentals": 10,
    "market_regime": 5,
}


def _factors(value: Decimal | None) -> dict:
    from app.analytics.scoring import FACTORS

    return {name: value for name in FACTORS}


def _policy(**overrides):
    base = eligibility_from_settings(ResearchSettings())
    if not overrides:
        return base
    data = {
        "version": base.version,
        "min_reserve_rao": base.min_reserve_rao,
        "min_age_blocks": base.min_age_blocks,
        "max_round_trip_impact": base.max_round_trip_impact,
        "reference_size_rao": base.reference_size_rao,
        "deregistration_risk_excludes": base.deregistration_risk_excludes,
        "near_bottom_count": base.near_bottom_count,
        "shortlist_cap": base.shortlist_cap,
        "immunity_blocks": base.immunity_blocks,
    }
    data.update(overrides)
    from app.application.research_snapshot import EligibilityPolicy

    return EligibilityPolicy(**data)


def _ready(data: dict | None = None, **kwargs):
    payload = build_fixture() if data is None else data
    book = FixtureBook(payload, load_chain_catalog())
    snapshot = get_snapshot_status(
        book,
        network="finney",
        block=PIN,
        block_hash="hash-8200",
        score_version=SCORE_VERSION,
        revision=1,
        policy=_policy(),
        catalog=book.catalog,
        config_version="research-snapshot-v1",
        dataset_revision="synthetic-market-v1",
        required_buckets=LOOKBACK_BUCKETS,
        **kwargs,
    )
    return book, snapshot


def test_chain_settings_keep_unknowns_null() -> None:
    catalog = load_chain_catalog()
    assert catalog.version == "chain-settings-v1"
    for key in ("subnet_limit", "immunity_period", "minimum_registration", "lock_rules", "swap_fee_rate", "emission_rule"):
        assert require_setting(catalog, key) is None
    assert catalog.entry("swap_fee_rate").code_default_not_a_chain_read == "33"
    assert spans_change(catalog, 8200, 9000) is True
    assert spans_change(catalog, 8200, 8200) is False


def test_research_defaults_load_from_config_and_env(tmp_path) -> None:
    settings = load_config(project_root() / "config" / "base.yaml", require_database=False, environ={}, env_file=tmp_path / "missing")
    assert settings.research.config_version == "research-snapshot-v1"
    assert settings.research.shortlist_cap == 3
    assert settings.research.min_reserve_tao == Decimal("100")
    assert settings.research.yield_mode == "not_modeled"
    changed = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_RESEARCH_SHORTLIST_CAP": "2", "BTIS_RESEARCH_MIN_AGE_BLOCKS": "10"},
        env_file=tmp_path / "missing",
    )
    assert changed.research.shortlist_cap == 2
    assert changed.research.min_age_blocks == 10
    text = (project_root() / "config" / "base.yaml").read_text(encoding="utf-8")
    assert "api_key" not in text
    assert "BTIS_XAI_API_KEY" not in text


def test_price_impact_matches_the_liquidity_rule() -> None:
    from app.application.research_snapshot import _impact

    assert _impact(None, 10) is None
    assert _impact(0, 10) == price_impact(0, 10) == Decimal(0)
    assert _impact(30, 10) == price_impact(30, 10)


def test_pinned_publication_ignores_a_later_revision() -> None:
    book, first = _ready()
    before = first.canonical()
    evidence = get_candidate_evidence(book, first, 10)
    changed = json.loads(json.dumps(next(item for item in book.data["publications"] if item["block_number"] == PIN)))
    for row in changed["rows"]:
        if row["lifecycle_id"] == 10:
            row["score"] = "96"
    book.publish_more(changed)
    _book, again = _ready(book.data)
    # The shared publication log is on the first book. Rebuild from the same publications
    # plus the change, which publish_more already stored on `book`.
    again = get_snapshot_status(
        book,
        network="finney",
        block=PIN,
        block_hash="hash-8200",
        score_version=SCORE_VERSION,
        revision=1,
        policy=_policy(),
        catalog=book.catalog,
        config_version="research-snapshot-v1",
        dataset_revision="synthetic-market-v1",
        required_buckets=LOOKBACK_BUCKETS,
    )
    assert again.canonical() == before
    assert get_candidate_evidence(book, again, 10) == evidence
    assert list_ranked_candidates(again) == again.shortlist
    newer = get_snapshot_status(
        book,
        network="finney",
        block=PIN,
        block_hash="hash-8200",
        score_version=SCORE_VERSION,
        revision=2,
        policy=_policy(),
        catalog=book.catalog,
        config_version="research-snapshot-v1",
        dataset_revision="synthetic-market-v1",
        required_buckets=LOOKBACK_BUCKETS,
    )
    assert newer.shortlist[0]["score"] == "96"
    assert newer.canonical() != before


def test_append_only_revision_and_checksum() -> None:
    identity = PublicationIdentity("finney", 10, "hash", SCORE_VERSION)
    meta = PublicationMeta({}, "research-snapshot-v1", SCORE_VERSION, "chain-settings-v1", None, "2026-12-06T00:00:00+00:00")
    book = ScorePublicationBook()
    rows = [{"as_of_block": 10, "coverage": None, "excluded_reason": None, "lifecycle_id": 1, "rank": 1, "score": "10", "score_version": SCORE_VERSION}]
    parts = [{"as_of_block": 10, "contribution": "1", "evidence": None, "factor": "liquidity", "factor_score": "10", "lifecycle_id": 1, "score_version": SCORE_VERSION, "weight_pct": "10"}]
    first = book.publish(identity, rows, parts, meta)
    again = book.publish(identity, rows, [dict(part) for part in parts], meta)
    assert again.revision == first.revision == 1
    assert len(book.revisions(identity)) == 1
    before = {item.revision: row_hash(item.payload) for item in book.revisions(identity)}
    changed = [dict(rows[0], score="11")]
    second = book.publish(identity, changed, parts, meta)
    assert second.revision == 2
    assert {item.revision: row_hash(item.payload) for item in book.revisions(identity) if item.revision == 1} == before
    stored, reason = book.read(identity, 1)
    assert reason is None and stored is not None and stored.payload == first.payload
    book.tamper(identity, 1)
    refused, reason = book.read(identity, 1)
    assert refused is None and reason == "checksum_mismatch"
    assert payload_checksum(first.payload) == first.checksum


def test_store_scores_does_not_overwrite_a_published_row() -> None:
    session = _FakeSession()
    session.info["score_publications"] = ScorePublicationBook()
    session.info["score_block_hash"] = "hash"
    row, components = score_rows(1, 10, _factors(Decimal(40)), WEIGHTS, market_kind="alpha_amm")
    assign_ranks([row])
    store_from(session, row, components)
    seal_stored_block(session, 10, row.score_version)
    replacement, parts = score_rows(1, 10, _factors(Decimal(90)), WEIGHTS, market_kind="alpha_amm")
    assign_ranks([replacement])
    before = row.score
    store_from(session, replacement, parts)
    assert row.score == before == Decimal(40)
    sealed = seal_stored_block(session, 10, row.score_version)
    assert sealed is not None and sealed.revision == 2
    identity = PublicationIdentity("finney", 10, "hash", row.score_version)
    old, reason = session.info["score_publications"].read(identity, 1)
    assert reason is None and old is not None and '"score":"40"' in old.payload.replace(" ", "")


def store_from(session, row, components) -> None:
    from app.analytics.scoring import store_scores

    store_scores(session, row, components)


class _FakeSession:
    def __init__(self) -> None:
        self.info: dict = {}
        self.score: OpportunityScore | None = None
        self.components: dict = {}

    def get(self, model, key):
        if model is OpportunityScore and self.score is not None:
            stored = (self.score.lifecycle_id, self.score.as_of_block, self.score.score_version)
            if stored == key:
                return self.score
        if model is ScoreComponent:
            return self.components.get(key)
        return None

    def add(self, row) -> None:
        self.score = row

    def add_all(self, rows) -> None:
        for row in rows:
            self.components[(row.lifecycle_id, row.as_of_block, row.score_version, row.factor)] = row

    def flush(self) -> None:
        return None

    def scalars(self, statement):
        if "score_components" in str(statement):
            return _All(list(self.components.values()))
        return _All([self.score] if self.score is not None else [])


class _All:
    def __init__(self, rows) -> None:
        self.rows = rows

    def all(self):
        return list(self.rows)


def test_fixture_cohort_shortlist_and_repeatability() -> None:
    data = build_fixture()
    book, snapshot = _ready(data)
    assert snapshot.status == "ready"
    assert snapshot.check is None
    assert snapshot.counts == _census(data, PIN)
    assert [row["lifecycle_id"] for row in snapshot.shortlist] == [10, 11, 12]
    assert snapshot.shortlist[0]["shortlist_rank"] == 1
    assert snapshot.decision["chain_settings_version"] == "chain-settings-v1"
    assert snapshot.decision["historical_mode"] == "historical"
    first = snapshot.canonical()
    for _ in range(10):
        _, again = _ready(data)
        assert again.canonical() == first
    states = {row["lifecycle_id"]: row["state"] for row in snapshot.rows}
    assert states[1] == "root"
    assert states[2] == "inactive"
    assert states[3] == "ranked"
    assert 4 not in states
    reasons = {row["lifecycle_id"]: row["eligibility_reason"] for row in snapshot.rows}
    assert reasons[14] == "below_min_reserve"
    assert reasons[15] == "below_min_age"
    assert reasons[16] == "round_trip_impact"
    assert reasons[17] == "data_quality"
    assert reasons[44] == "missing_impact"
    assert reasons[29] == "unscored"
    assert reasons[19] == "missing:liquidity"
    zero_spot = next(row for row in snapshot.rows if row["lifecycle_id"] == 8)
    missing_spot = next(row for row in snapshot.rows if row["lifecycle_id"] == 9)
    assert zero_spot["spot_rao"] == "0"
    assert missing_spot["spot_rao"] is None
    assert all(row["deregistration_risk"] is None for row in snapshot.rows)


def test_fixture_file_checksum_matches_the_manifest(tmp_path) -> None:
    manifest = write_fixture(tmp_path)
    text = (tmp_path / "snapshot.json").read_text(encoding="utf-8")
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == manifest["checksum_sha256"]
    assert json.loads(text)["label"] == "synthetic"
    assert json.loads(text)["seed"] == 20261206


def test_survivorship_and_reused_netuid() -> None:
    data = build_fixture()
    book = FixtureBook(data, load_chain_catalog())
    pinned = _status(book, PIN, "hash-8200")
    later = _status(book, 9100, "hash-9100")
    assert any(row["lifecycle_id"] == 3 and row["state"] == "ranked" for row in pinned.rows)
    assert any(row["lifecycle_id"] == 3 and row["state"] == "inactive" and row["end_reason"] == "deregistered" for row in later.rows)
    assert all(row["lifecycle_id"] != 4 for row in pinned.rows)
    assert any(row["lifecycle_id"] == 4 and row["netuid"] == 7 and row["state"] == "unscored" for row in later.rows)


def test_each_block_and_late_data() -> None:
    book, snapshot = _ready()
    before = snapshot.canonical()
    evidence = get_candidate_evidence(book, snapshot, 10)
    book.append_pool({"block_number": 8300, "lifecycle_id": 10, "spot_price_rao": 1, "tao_reserve_rao": 1})
    book.append_late_record({"factor": "liquidity", "lifecycle_id": 10, "arrived_after_block": PIN + 1})
    again = _status(book, PIN, "hash-8200")
    assert again.canonical() == before
    assert get_candidate_evidence(book, again, 10) == evidence
    assert evidence["spot_rao"] == str(5 * 1_000_000_000)
    assert evidence["quotes"]
    assert evidence["flows"] and evidence["whales"]
    spanned = _status(book, PIN, "hash-8200", window_end=9000)
    assert spanned.settings_span is True
    assert "subnet_limit" in spanned.settings_gaps
    flagged = get_snapshot_status(
        book,
        network="finney",
        block=PIN,
        block_hash="hash-8200",
        score_version=SCORE_VERSION,
        revision=1,
        policy=_policy(immunity_blocks=1000),
        catalog=book.catalog,
        config_version="research-snapshot-v1",
        dataset_revision="synthetic-market-v1",
        required_buckets=LOOKBACK_BUCKETS,
    )
    risk = next(row for row in flagged.rows if row["lifecycle_id"] == 18)
    assert risk["deregistration_risk"] is True
    assert risk["eligibility_reason"] is None


def test_blocked_snapshots_return_the_first_failing_check() -> None:
    book, _snapshot = _ready()
    assert _status(book, 1, "hash-1").check == "block_not_stored"
    assert _status(book, PIN, "hash-wrong").check == "hash_mismatch"
    assert _status(book, 8700, "hash-8700").check == "unsupported_runtime"
    assert _status(book, 8600, "hash-8600").check == "partial_warmup"
    assert _status(book, 8500, "hash-8500").check == "stale_watermark"
    book.publications.tamper(PublicationIdentity("finney", PIN, "hash-8200", SCORE_VERSION), 1)
    refused = _status(book, PIN, "hash-8200")
    assert refused.check == "checksum_mismatch"
    assert refused.shortlist == ()
    assert CHECK_ORDER.index("unsupported_runtime") < CHECK_ORDER.index("partial_warmup")


def test_zero_eligible_is_an_empty_shortlist() -> None:
    book = FixtureBook(build_fixture(), load_chain_catalog())
    snapshot = _status(book, 8100, "hash-8100")
    assert snapshot.status == "empty"
    assert snapshot.check is None
    assert snapshot.shortlist == ()
    assert snapshot.reason_totals["below_min_reserve"] > 0


def test_screen_one_pin_does_not_call_latest() -> None:
    class _Reader:
        def __init__(self) -> None:
            self.latest_calls = 0

        def gate(self, *, consistent: bool, stream: str) -> Gate:
            return Gate("ready", stream, PIN, NOW)

        def ranked(self, limit: int):
            return ()

        def latest(self, lifecycle_id: int):
            self.latest_calls += 1
            return {"lifecycle_id": lifecycle_id, "as_of_block": 1, "score_version": "new", "rank": 1}

        def pinned(self, lifecycle_id: int, block: int, score_version: str, revision: int):
            assert (block, score_version, revision) == (PIN, SCORE_VERSION, 1)
            return {"lifecycle_id": lifecycle_id, "as_of_block": PIN, "score_version": score_version, "rank": 4}

        def components(self, lifecycle_id: int, as_of_block: int, score_version: str):
            return ({"factor": "liquidity", "as_of_block": as_of_block, "score_version": score_version},)

        def worker(self, stream: str) -> WorkerFact:
            return WorkerFact(NOW, None)

    reader = _Reader()
    result = screen_one(
        reader,
        stream="analytics_scores",
        lifecycle_id=10,
        consistent=True,
        now=NOW,
        stale_after=timedelta(seconds=90),
        stall_after=timedelta(minutes=3),
        pin_block=PIN,
        pin_version=SCORE_VERSION,
        pin_revision=1,
    )
    assert reader.latest_calls == 0
    assert result.rows[0]["as_of_block"] == PIN
    assert result.rows[0]["rank"] == 4


def test_migration_guard_refuses_btis_and_non_test_names() -> None:
    with pytest.raises(RuntimeError):
        assert_migration_database("btis")
    with pytest.raises(RuntimeError):
        assert_migration_database("BTIS")
    with pytest.raises(RuntimeError):
        assert_migration_database("btis_research")
    with pytest.raises(RuntimeError):
        assert_migration_database(None)
    assert_migration_database("btis_test")
    assert_migration_database("btis_research_test")
    source = (project_root() / "migrations" / "versions" / "0350_score_publications.py").read_text(encoding="utf-8")
    assert "assert_migration_database" in source
    assert "reject_score_publication_change" in source
    assert "ALTER TABLE btis.subnet_pool_snapshots" not in source
    assert "CREATE INDEX" not in source


def _status(book: FixtureBook, block: int, block_hash: str, **kwargs):
    return get_snapshot_status(
        book,
        network="finney",
        block=block,
        block_hash=block_hash,
        score_version=SCORE_VERSION,
        revision=1,
        policy=_policy(),
        catalog=book.catalog,
        config_version="research-snapshot-v1",
        dataset_revision="synthetic-market-v1",
        required_buckets=LOOKBACK_BUCKETS,
        **kwargs,
    )


def _census(data: dict, block: int) -> dict:
    members = [row for row in data["lifecycles"] if int(row["first_seen_block"]) <= block]
    root = sum(1 for row in members if row["market_kind"] != "alpha_amm" and not _inactive(row, block))
    inactive = sum(1 for row in members if _inactive(row, block))
    alpha = [row for row in members if row["market_kind"] == "alpha_amm" and not _inactive(row, block)]
    published = next(item for item in data["publications"] if item["block_number"] == block)
    scored = {int(row["lifecycle_id"]): row for row in published["rows"]}
    excluded = 0
    ranked = 0
    unscored = 0
    for row in alpha:
        stored = scored.get(int(row["lifecycle_id"]))
        if stored is None:
            unscored += 1
        elif stored["score"] is None:
            excluded += 1
        else:
            ranked += 1
    return {
        "alpha": ranked + excluded + unscored,
        "excluded": excluded,
        "inactive": inactive,
        "ranked": ranked,
        "root": root,
        "unscored": unscored,
    }


def _inactive(row: dict, block: int) -> bool:
    ended = row.get("ended_block")
    return ended is not None and int(ended) <= block
