"""The selector scores the training rows. A holdout read is refused."""

import pytest
from decimal import Decimal

from app.backtesting.optimize import Axis, HoldoutSealed, Row, TrainView, search
from app.core.errors import ConfigError


def _objective(view: TrainView, params: dict[str, int]) -> Decimal:
    return Decimal(sum(row.value for row in view.rows()) + params["size"])


def test_selection_cannot_read_the_holdout() -> None:
    rows = (Row(1, 10), Row(2, 20), Row(3, 100))
    view = TrainView(rows, train_end=2)
    with pytest.raises(HoldoutSealed):
        view.holdout()
    report = search(view, (Axis("size", 1, 2),), _objective, method="grid", budget=10, seed=1)
    assert [trial.score for trial in report.trials] == [Decimal(31), Decimal(32)]
    assert report.selected_index == 1
    assert report.holdout_score is None
    assert "training window" in report.warning

    def _peek(sample: TrainView, params: dict[str, int]) -> Decimal:
        del params
        sample.holdout()
        return Decimal(1)

    with pytest.raises(HoldoutSealed):
        search(view, (Axis("size", 1, 1),), _peek, method="grid", budget=5, seed=1)


def test_failures_are_kept_and_the_seed_repeats() -> None:
    view = TrainView((Row(1, 5),), train_end=1)
    axes = (Axis("size", 1, 3),)

    def _sometimes(sample: TrainView, params: dict[str, int]) -> Decimal | None:
        del sample
        if params["size"] == 2:
            raise ConfigError("rejected")
        return Decimal(params["size"])

    report = search(view, axes, _sometimes, method="grid", budget=2, seed=7)
    assert [trial.status for trial in report.trials] == ["completed", "failed"]
    assert report.trial_count == 2
    assert report.selected_index == 0
    assert report.trials[1].score is None
    first = search(view, axes, _sometimes, method="random", budget=4, seed=11)
    second = search(view, axes, _sometimes, method="random", budget=4, seed=11)
    assert [trial.params for trial in first.trials] == [trial.params for trial in second.trials]
    with pytest.raises(ConfigError, match="bounded"):
        search(view, (Axis("size", 3, 1),), _sometimes, method="grid", budget=1, seed=1)
