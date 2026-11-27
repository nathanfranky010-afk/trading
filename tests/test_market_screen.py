"""A pinned screen stays on one block. Later scores and reserves are not part of that decision."""

from app.analytics.scoring import IDENTITY_VERSION, SCORE_VERSION
from app.application.market_screen import BlockPin, Membership, Observation, StoredScore, market_screen
from app.config.loader import project_root

ALLOWED = frozenset({SCORE_VERSION, IDENTITY_VERSION})
PIN = 100
WIDE = 2**53 + 9


class _Book:
    def __init__(self) -> None:
        self.calls = {"block": 0, "members": 0, "scores": 0, "observations": 0, "signals": 0}
        self.members_at = _cohort()
        self.score_rows = {row.lifecycle_id: row for row in _scores()}
        self.score_rows[1] = StoredScore(1, "10", 1, None)
        self.later = {1: StoredScore(1, "99", 1, None)}
        self.pools = {1: Observation(1, str(WIDE), "500000000"), 2: Observation(2, None, "1")}
        self.later_pool = {1: Observation(1, "1", "1")}
        self.signal_rows = ((1, "BUY"), (2, "BUY"), (2, "SELL"))

    def block(self, number: int) -> BlockPin | None:
        self.calls["block"] += 1
        if number != PIN:
            return None
        return BlockPin(PIN, "hash-100")

    def members(self, block: int) -> tuple[Membership, ...]:
        self.calls["members"] += 1
        assert block == PIN
        return self.members_at

    def scores(self, block: int, version: str) -> tuple[StoredScore, ...]:
        self.calls["scores"] += 1
        assert block == PIN
        assert version == SCORE_VERSION
        return tuple(self.score_rows.values())

    def observations(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[Observation, ...]:
        self.calls["observations"] += 1
        assert block == PIN
        assert self.later_pool[1].reserve_rao not in {row.reserve_rao for row in self.pools.values() if row.lifecycle_id == 1}
        return tuple(self.pools[key] for key in lifecycle_ids if key in self.pools)

    def signals(self, block: int, lifecycle_ids: tuple[int, ...]) -> tuple[tuple[int, str], ...]:
        self.calls["signals"] += 1
        assert block == PIN
        return tuple(row for row in self.signal_rows if row[0] in lifecycle_ids)


def _cohort() -> tuple[Membership, ...]:
    rows = [
        Membership(index, index, "alpha_amm", 1, None)
        for index in range(1, 129)
    ]
    rows.append(Membership(129, 0, "root", 1, None))
    rows.append(Membership(130, 200, "alpha_amm", 1, 50))
    rows.append(Membership(131, 1, "alpha_amm", 1, 40))
    return tuple(rows)


def _scores() -> tuple[StoredScore, ...]:
    ranked = tuple(StoredScore(index, "80", index, None) for index in range(1, 101))
    excluded = tuple(StoredScore(index, None, None, "missing:liquidity") for index in range(101, 121))
    return ranked + excluded


def _walk(book: _Book) -> list[dict]:
    seen: list[dict] = []
    cursor = None
    for _ in range(6):
        page = market_screen(
            book,
            block=PIN,
            version=SCORE_VERSION,
            allowed_versions=ALLOWED,
            block_hash="hash-100",
            limit=50,
            cursor=cursor,
        )
        assert page.status == "ok"
        assert page.counts == {"ranked": 100, "excluded": 20, "unscored": 8, "root": 1, "inactive": 2, "alpha": 128}
        assert page.decision["block_hash"] == "hash-100"
        assert page.decision["score_version"] == SCORE_VERSION
        seen.extend(page.rows)
        cursor = page.next_cursor
        if cursor is None:
            break
    return seen


def test_the_use_case_imports_neither_fastapi_nor_sqlalchemy() -> None:
    source = (project_root() / "app" / "application" / "market_screen.py").read_text(encoding="utf-8")
    assert "fastapi" not in source
    assert "sqlalchemy" not in source


def test_a_large_cohort_is_navigable_and_later_inputs_stay_out() -> None:
    book = _Book()
    rows = _walk(book)
    assert len(rows) == 131
    assert len({row["lifecycle_id"] for row in rows}) == 131
    assert [row["state"] for row in rows].count("ranked") == 100
    assert {row["state"] for row in rows if row["netuid"] == 0} == {"root"}
    reused = [row for row in rows if row["netuid"] == 1]
    assert {row["lifecycle_id"] for row in reused} == {1, 131}
    assert {row["state"] for row in reused} == {"ranked", "inactive"}
    first = rows[0]
    assert first["lifecycle_id"] == 1
    assert first["reserve_rao"] == str(WIDE)
    assert first["score"] == "10"
    assert first["signal"] == "BUY"
    second = next(row for row in rows if row["lifecycle_id"] == 2)
    assert second["signal"] == "ambiguous"
    assert "spot" not in first["missing"]
    unscored = next(row for row in rows if row["lifecycle_id"] == 121)
    assert unscored["state"] == "unscored"
    assert "score" in unscored["missing"]
    assert book.calls == {"block": 3, "members": 3, "scores": 3, "observations": 3, "signals": 3}


def test_an_unsupported_version_and_a_hash_mismatch_return_no_rows() -> None:
    book = _Book()
    refused = market_screen(book, block=PIN, version="other", allowed_versions=ALLOWED)
    assert refused.status == "unsupported_version"
    assert refused.rows == ()
    assert book.calls["scores"] == 0
    mismatch = market_screen(
        book,
        block=PIN,
        version=SCORE_VERSION,
        allowed_versions=ALLOWED,
        block_hash="other",
    )
    assert mismatch.status == "hash_mismatch"
    assert mismatch.rows == ()
    missing = market_screen(book, block=PIN + 5, version=SCORE_VERSION, allowed_versions=ALLOWED)
    assert missing.status == "block_not_stored"
