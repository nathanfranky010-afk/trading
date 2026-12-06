"""Paper position cap, rotation inputs, fusion RSI, and relative-value legs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from app.config.loader import load_config, project_root
from app.paper.policy import stored_policy
from app.risk.decision import Policy, RiskRequest, evaluate
from app.risk.paper import _positions
from app.strategy.inputs import holdings_at
from app.strategy.measurements import (
    StoredQuote,
    advantage_from_score,
    derived_pairs,
    rotation_inputs,
    shared_closes,
    split_prices,
    technical_factor,
)
from app.strategy.publish import INPUT_VERSION

WHEN = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)
TAO = 1_000_000_000
MISSING = Path("/tmp/btis-no-such-env-file")


def _request(**changes) -> RiskRequest:
    values = dict(
        signal_id="sig",
        signal_block=10,
        expires_at=WHEN + timedelta(minutes=5),
        evaluated_at=WHEN,
        strategy="buy_and_hold",
        strategy_version="0",
        lifecycle_id=2,
        netuid=1,
        block_number=10,
        spec_version=493,
        action="BUY",
        requested_rao=TAO,
        equity_rao=100 * TAO,
        cash_rao=100 * TAO,
        held_alpha_rao=0,
        spot_rao=5_000_000,
        reserve_tao_rao=20_000 * TAO,
        quote_size_rao=TAO,
        quote_output_rao=1_000,
        quote_slippage_rao=0,
        spot_block=10,
        peak_equity_rao=100 * TAO,
        regime="sideways",
        correlation=Decimal("0"),
        correlation_observations=30,
        returns=(Decimal("0.01"), Decimal("-0.01")),
        whale_count=0,
        execution_enabled=False,
    )
    values.update(changes)
    return RiskRequest(**values)


def test_pinned_holdings_mark_an_open_lifecycle_and_a_later_snapshot_is_hidden() -> None:
    pinned = holdings_at(((5, {"2": 4}), (9, {"2": 99})), 5)
    assert pinned.alpha_rao_by_lifecycle == {2: 4}
    already, count = _positions(pinned.alpha_rao_by_lifecycle, 2)
    assert already is True
    assert count == 1
    hidden = holdings_at(((9, {"2": 4}),), 5)
    assert hidden.observed is False
    hidden_book = {} if hidden.alpha_rao_by_lifecycle is None else hidden.alpha_rao_by_lifecycle
    empty_already, empty_count = _positions(hidden_book, 2)
    assert empty_already is False
    assert empty_count == 0
    assert _positions(None, 2) == (False, None)


def test_paper_policy_refuses_a_second_buy_unless_scale_in_is_configured() -> None:
    bare = stored_policy(
        type("Row", (), {"enforce_reserve": True, "require_expiry": True, "require_quote": True, "require_regime": True, "require_correlation": True, "require_volatility": True, "require_drawdown": True, "max_spot_age_blocks": 5, "max_drawdown_rao": None, "risk_budget": Decimal("0.01"), "stop_distance": Decimal("0.05")})()
    )
    assert bare.version == "btrs-paper-policy-v1"
    assert bare.max_open_positions == 3
    assert bare.allow_scale_in is False
    assert Policy().max_open_positions is None
    policy = Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"), max_open_positions=3, allow_scale_in=False, version=bare.version)
    decision = evaluate(policy, _request(lifecycle_already_open=True, open_positions=1, held_alpha_rao=4))
    assert decision.verdict == "REJECT"
    assert decision.reason == "position_limit"
    assert decision.execution_enabled is False
    allowed = evaluate(
        Policy(risk_budget=Decimal("0.01"), stop_distance=Decimal("0.05"), max_open_positions=3, allow_scale_in=True),
        _request(lifecycle_already_open=True, open_positions=1),
    )
    assert allowed.verdict == "APPROVE"


def test_rotation_inputs_ignore_a_later_quote_and_keep_missing() -> None:
    quotes = (
        StoredQuote(5, "tao_to_alpha", TAO, 800, 20, Decimal("0.02"), False),
        StoredQuote(9, "tao_to_alpha", TAO, 900, 50, Decimal("0.05"), False),
        StoredQuote(5, "alpha_to_tao", 800, TAO - 30, None, None, False),
        StoredQuote(5, "tao_to_alpha", TAO, 1, 7, Decimal("0.01"), True),
    )
    entry, exit_cost, advantage, penalty = rotation_inputs(quotes, block=5, reference_rao=TAO, score=Decimal("50"))
    assert entry == 20
    assert exit_cost is None
    assert advantage == advantage_from_score(Decimal("50"), TAO)
    assert advantage == TAO // 2
    assert penalty == Decimal("0.02")
    missing = rotation_inputs((), block=5, reference_rao=TAO, score=None)
    assert missing == (None, None, None, None)
    assert advantage_from_score(None, TAO) is None


def test_relative_legs_and_rsi_do_not_invent_values() -> None:
    left = {WHEN: 10, WHEN + timedelta(minutes=5): None, WHEN + timedelta(minutes=10): 12}
    right = {WHEN: 8, WHEN + timedelta(minutes=5): 9, WHEN + timedelta(minutes=10): 11, WHEN + timedelta(minutes=15): 20}
    shared_left, shared_right = shared_closes(left, right, as_of=WHEN + timedelta(minutes=15))
    assert [moment for moment, _price in shared_left] == [moment for moment, _price in shared_right]
    assert shared_left[-1][0] == WHEN + timedelta(minutes=10)
    assert shared_left[1][1] is None
    assert split_prices(shared_left, 1, 2, 1) is not None
    assert split_prices(shared_left, 1, 4, 2) is None
    legs = split_prices(shared_left, 1, 2, 1)
    assert legs is not None and legs[0].short_available is False
    assert legs[0].timestamps[-1] < legs[1].timestamps[0]
    pairs = derived_pairs(
        ((1, 2, 5, Decimal("0.8"), 30), (1, 2, 9, Decimal("0.2"), 40), (3, 4, 5, Decimal("0.9"), 10)),
        block=5,
        minimum=Decimal("0.5"),
        min_observations=30,
        limit=5,
    )
    assert pairs == ((1, 2),)
    assert technical_factor(Decimal("40")) == Decimal("40")
    assert technical_factor(Decimal("101")) is None
    assert technical_factor(None) is None
    settings = load_config(project_root() / "config" / "base.yaml", require_database=False, environ={}, env_file=MISSING)
    assert settings.paper.risk.max_open_positions == 3
    assert settings.paper.risk.allow_scale_in is False
    assert settings.strategy_publisher.derive_pairs is False
    assert settings.strategy_publisher.relative_pairs == []
    assert INPUT_VERSION == "btss-publish-v5"
