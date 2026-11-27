"""A later block cannot change a frozen shortlist. A missing quote is a refusal, not a zero."""

from decimal import Decimal

from app.backtesting.shortlist import HYPOTHESES, Outcome, evaluate

PIN = (
    Outcome(10, 1, Decimal("80"), 1_000, Decimal("2"), 500, None, 10, True),
    Outcome(10, 2, Decimal("70"), 900, Decimal("1"), 100, None, 10, True),
    Outcome(10, 3, Decimal("10"), 100, Decimal("-1"), -50, None, 10, True),
    Outcome(20, 1, Decimal("1"), 1_000, Decimal("2"), 200, None, 10, True),
    Outcome(20, 2, Decimal("99"), 900, Decimal("1"), None, "no_quote", None, True),
    Outcome(20, 4, Decimal("50"), 50, Decimal("3"), 5, None, 1, True),
    Outcome(30, 1, Decimal("80"), 1_000, Decimal("2"), 50, None, 1, True),
    Outcome(30, 2, Decimal("70"), 900, Decimal("1"), 25, None, 1, False),
)


def test_hypotheses_keep_flow_coverage_on_the_stored_windows() -> None:
    assert HYPOTHESES == ("15m", "1h", "4h")
    first = evaluate(PIN[:6], hypothesis="15m", top_k=1, folds=((20, 20),), embargo_blocks=0, initial_tao_rao=10_000)
    rotation = evaluate(PIN[:6], hypothesis="4h", top_k=1, folds=((20, 20),), embargo_blocks=0, initial_tao_rao=10_000)
    assert first.flow_coverage is True
    assert rotation.flow_coverage is False
    assert first.status == "research"
    assert rotation.status == "research"


def test_a_later_block_does_not_change_the_frozen_names() -> None:
    early = evaluate(PIN[:6], hypothesis="1h", top_k=2, folds=((20, 20), (30, 30)), embargo_blocks=0, initial_tao_rao=10_000)
    late = evaluate(PIN, hypothesis="1h", top_k=2, folds=((20, 20), (30, 30)), embargo_blocks=0, initial_tao_rao=10_000)
    assert early.folds[0].frozen == (1, 2)
    assert late.folds[0].frozen == early.folds[0].frozen
    assert late.folds[0].net_pnl_rao is None
    assert late.folds[0].refusals == ("no_quote",)
    assert late.folds[0].excess_vs_cash_rao is None
    assert late.folds[0].joined == (4,)


def test_the_same_manifest_replays_the_same_accounting() -> None:
    kwargs = {"hypothesis": "15m", "top_k": 2, "folds": ((20, 20), (30, 30)), "embargo_blocks": 5, "initial_tao_rao": 10_000, "block_length": 1}
    first = evaluate(PIN, **kwargs)
    second = evaluate(tuple(reversed(PIN)), **kwargs)
    assert first.manifest_sha256 == second.manifest_sha256
    assert first.folds[0].frozen == second.folds[0].frozen
    assert first.folds[-1].holdout is True
    assert first.folds[0].sample_count == first.folds[0].fills
    assert first.folds[0].uncertainty_drawdown_rao is None or len(first.folds[0].uncertainty_drawdown_rao) == 2


def test_an_embargo_drops_the_overlapping_train_decision() -> None:
    withheld = evaluate(PIN, hypothesis="1h", top_k=1, folds=((20, 20),), embargo_blocks=15, initial_tao_rao=10_000)
    assert withheld.embargo_blocks == 15
    assert withheld.folds[0].frozen == ()
    assert withheld.folds[0].net_pnl_rao is None
    assert withheld.folds[0].spearman is None
