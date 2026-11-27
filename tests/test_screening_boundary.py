"""Screening reads through a port. The use case does not import the web framework or the database driver."""

from datetime import datetime, timedelta, timezone

from app.application.screening import Gate, WorkerFact, screen, screen_one
from app.config.loader import project_root

NOW = datetime(2026, 11, 27, 16, 0, tzinfo=timezone.utc)
STALE = timedelta(seconds=90)
STALL = timedelta(minutes=3)


class _Reader:
    def __init__(self, gate: Gate, rows: tuple[dict, ...] = (), worker: WorkerFact | None = None) -> None:
        self.gate_row = gate
        self.rows = rows
        self.worker_fact = worker or WorkerFact(NOW, None)
        self.ranked_calls = 0

    def gate(self, *, consistent: bool, stream: str) -> Gate:
        return self.gate_row

    def ranked(self, limit: int) -> tuple[dict, ...]:
        self.ranked_calls += 1
        return self.rows[:limit]

    def latest(self, lifecycle_id: int) -> dict | None:
        for row in self.rows:
            if row["lifecycle_id"] == lifecycle_id:
                return row
        return None

    def components(self, lifecycle_id: int, as_of_block: int, score_version: str) -> tuple[dict, ...]:
        return ({"factor": "flow", "as_of_block": as_of_block, "score_version": score_version},)

    def worker(self, stream: str) -> WorkerFact:
        return self.worker_fact


def test_the_use_case_imports_neither_fastapi_nor_sqlalchemy() -> None:
    source = (project_root() / "app" / "application" / "screening.py").read_text(encoding="utf-8")
    assert "fastapi" not in source
    assert "sqlalchemy" not in source
    adapter = (project_root() / "app" / "infrastructure" / "screening.py").read_text(encoding="utf-8")
    assert "session.add" not in adapter
    assert "session.commit" not in adapter
    assert "session.delete" not in adapter
    assert "bittensor" not in adapter


def test_a_fake_reader_returns_stored_rows_without_a_database() -> None:
    reader = _Reader(
        Gate("ready", "analytics_scores", 10, NOW),
        ({"lifecycle_id": 7, "as_of_block": 10, "score_version": "v", "rank": 1, "score": "80"},),
    )
    result = screen(
        reader,
        stream="analytics_scores",
        limit=100,
        sort="rank",
        consistent=True,
        now=NOW,
        stale_after=STALE,
        stall_after=STALL,
    )
    assert result.status == "ok"
    assert result.rows[0]["rank"] == 1
    assert result.coverage["stream"] == "analytics_scores"
    assert result.coverage["last_block"] == 10
    assert result.coverage["freshness"] == "current"
    assert result.coverage["lag_blocks"] is None


def test_a_paused_worker_leaves_the_last_rows_readable_and_stale() -> None:
    reader = _Reader(
        Gate("ready", "analytics_scores", 10, NOW - timedelta(minutes=10)),
        ({"lifecycle_id": 7, "as_of_block": 10, "score_version": "v", "rank": 1},),
        WorkerFact(NOW - timedelta(minutes=10), 4),
    )
    result = screen(
        reader,
        stream="analytics_scores",
        limit=100,
        sort="rank",
        consistent=True,
        now=NOW,
        stale_after=STALE,
        stall_after=STALL,
    )
    assert result.status == "ok"
    assert result.rows[0]["lifecycle_id"] == 7
    assert result.coverage["freshness"] == "stale"
    assert result.coverage["lag_blocks"] == 4


def test_no_checkpoint_does_not_read_scores() -> None:
    reader = _Reader(Gate("not_ready", None, None, None))
    result = screen(
        reader,
        stream="analytics_scores",
        limit=100,
        sort="rank",
        consistent=True,
        now=NOW,
        stale_after=STALE,
        stall_after=STALL,
    )
    assert result.status == "not_ready"
    assert reader.ranked_calls == 0
    missing = screen_one(
        reader,
        stream="analytics_scores",
        lifecycle_id=7,
        consistent=True,
        now=NOW,
        stale_after=STALE,
        stall_after=STALL,
    )
    assert missing.status == "not_ready"


def test_an_unknown_sort_is_refused_before_a_read() -> None:
    reader = _Reader(Gate("ready", "analytics_scores", 10, NOW))
    result = screen(
        reader,
        stream="analytics_scores",
        limit=100,
        sort="score",
        consistent=True,
        now=NOW,
        stale_after=STALE,
        stall_after=STALL,
    )
    assert result.status == "invalid_sort"
    assert reader.ranked_calls == 0


def test_worker_commands_and_paper_checks_stay_in_place() -> None:
    root = project_root()
    analytics = (root / "app" / "workers" / "analytics.py").read_text(encoding="utf-8")
    live = (root / "app" / "workers" / "live.py").read_text(encoding="utf-8")
    backfill = (root / "app" / "workers" / "backfill.py").read_text(encoding="utf-8")
    web = (root / "app" / "api" / "app.py").read_text(encoding="utf-8")
    assert "--run" in analytics and "--follow" in analytics
    assert "--collect" in live
    assert 'add_parser("gap"' in backfill and 'add_parser("range"' in backfill
    assert "require_test_database" in web
