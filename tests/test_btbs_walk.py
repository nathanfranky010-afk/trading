"""A training row that reaches the test segment fails the fold."""

import pytest

from app.backtesting.walk import Observation, require_past, walk
from app.core.errors import ConfigError


def _samples() -> tuple[Observation, ...]:
    rows = [Observation(block, block, block) for block in range(1, 9)]
    rows[1] = Observation(2, 4, 2)
    return tuple(rows)


def test_a_label_that_reaches_the_test_is_purged() -> None:
    seen: list[tuple[int, ...]] = []

    def select(rows: tuple[Observation, ...]) -> dict[str, int]:
        seen.append(tuple(row.block for row in rows))
        return {"size": len(rows)}

    def score(rows: tuple[Observation, ...], params: dict[str, int]) -> int:
        assert params == {"size": len(seen[-1])}
        return 5 if rows[0].block == 3 else 7

    report = walk(
        _samples(),
        mode="expanding",
        train_blocks=2,
        test_blocks=2,
        source_version="spec-491",
        initial_capital_rao=100,
        select=select,
        score_test=score,
    )
    assert seen[0] == (1,)
    assert report.folds[0].purged_blocks == (2,)
    assert report.folds[0].test_start == 3
    assert report.folds[0].params == {"size": 1}
    assert report.folds[0].source_version == "spec-491"
    assert report.out_of_sample_equity_tao_rao == 119
    with pytest.raises(ConfigError, match="future data"):
        require_past((Observation(3, 3, 1),), 3)


def test_validation_stays_out_of_training_and_rolling_keeps_its_length() -> None:
    seen: list[tuple[int, ...]] = []

    def select(rows: tuple[Observation, ...]) -> dict[str, int]:
        seen.append(tuple(row.block for row in rows))
        return {"size": len(rows)}

    report = walk(
        tuple(Observation(block, block, block) for block in range(1, 7)),
        mode="expanding",
        train_blocks=2,
        embargo=1,
        validation_blocks=1,
        test_blocks=1,
        source_version="spec-491",
        initial_capital_rao=10,
        select=select,
        score_test=lambda rows, params: rows[0].value,
    )
    assert seen == [(1, 2)]
    assert report.folds[0].validation_start == 4
    assert report.folds[0].test_start == 5
    rolling = walk(
        tuple(Observation(block, block, block) for block in range(1, 9)),
        mode="rolling",
        train_blocks=2,
        test_blocks=2,
        source_version="spec-491",
        initial_capital_rao=10,
        select=select,
        score_test=lambda rows, params: None,
    )
    assert [fold.train_start for fold in rolling.folds] == [1, 3, 5]
    assert rolling.out_of_sample_equity_tao_rao is None


def test_labels_reaching_embargo_or_validation_do_not_enter_selection() -> None:
    rows = tuple(Observation(i, {2: 4, 3: 5}.get(i, i), i) for i in range(1, 9))
    result = walk(rows, mode="expanding", train_blocks=3, embargo=1, validation_blocks=1,
                  test_blocks=2, source_version="test", initial_capital_rao=100,
                  select=lambda train: {"count": len(train)}, score_test=lambda rows, params: 0)
    assert result.folds[0].purged_blocks == (2, 3)
    assert result.folds[0].params == {"count": 1}
