"""Publisher inputs stay block-pinned. A missing value is not filled with zero."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.paper.policy import stored_policy
from app.strategy.contracts import decision_id
from app.strategy.inputs import (
    choose_holdings_account,
    contiguous_window,
    fusion_factors,
    holdings_at,
    map_regime_label,
    rotation_candidate,
    whale_trades,
    window_trades,
)
from app.strategy.momentum import MomentumStrategy
from app.strategy.publish import INPUT_VERSION

WHEN = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)


def test_holdings_use_the_snapshot_at_or_before_the_pin() -> None:
    snapshots = (
        (5, {"10": 4}),
        (9, {"10": 99}),
    )
    pinned = holdings_at(snapshots, 5)
    assert pinned.observed is True
    assert pinned.alpha_rao_by_lifecycle == {10: 4}
    assert holdings_at(snapshots, 4).observed is False
    assert holdings_at(snapshots, 4).alpha_rao_by_lifecycle is None
    assert choose_holdings_account(((34, "paper", "REALTIME_PAPER"),), None) == 34
    assert choose_holdings_account(((1, "a", "REALTIME_PAPER"), (2, "b", "REALTIME_PAPER")), None) is None
    assert choose_holdings_account(((1, "a", "REALTIME_PAPER"), (2, "b", "HISTORICAL_REPLAY")), "b") == 2


def test_whale_flow_and_fusion_drop_later_rows_and_keep_missing() -> None:
    trades = whale_trades(
        (
            (7, 10, "large_buy", "cold", 1, 5),
            (7, 11, "large_buy", "cold", 2, 9),
            (7, 10, "large_transfer", "cold", 3, 100),
            (7, 10, "large_buy", "cold", None, 8),
            (8, 10, "large_sell", "other", 4, 1),
        ),
        7,
        10,
    )
    assert [(row.kind, row.tao_net_rao, row.event_index) for row in trades] == [("alpha_buy", 5, 1)]
    window = window_trades(
        (
            (7, 10, WHEN, "alpha_buy", 5, 5),
            (7, 12, WHEN + timedelta(minutes=1), "alpha_buy", 50, 50),
            (7, 10, WHEN + timedelta(minutes=20), "alpha_sell", 1, 1),
        ),
        lifecycle_id=7,
        block=10,
        start=WHEN,
        end=WHEN + timedelta(minutes=15),
    )
    assert len(window) == 1
    assert window[0].tao_net_rao == 5
    factors = fusion_factors({"price_momentum": Decimal("80"), "capital_flow": None})
    assert factors[0].value == Decimal("80")
    assert factors[1].value is None
    assert factors[1].name == "capital_flow"
    assert all(factor.value != 0 for factor in factors if factor.value is None)


def test_momentum_window_keeps_a_gap_and_drops_an_older_one() -> None:
    closes = (None, 1, 2, 3, 4)
    volumes = (0, 1, 1, 1, 1)
    candles = tuple(range(5))
    kept, _volumes, _bars = contiguous_window(closes, volumes, candles, 3)
    assert kept == (2, 3, 4)
    missing, _, _ = contiguous_window((1, None), (1, 1), (0, 1), 2)
    assert missing[-1] is None
    strategy = MomentumStrategy()
    assert strategy.lookback == 26


def test_regime_map_stays_off_and_rotation_costs_stay_missing() -> None:
    assert map_regime_label("sideways", {"sideways": "range_bound"}, enabled=False) == "sideways"
    assert map_regime_label("sideways", {"sideways": "range_bound"}, enabled=True) == "range_bound"
    assert map_regime_label("bullish", {"sideways": "range_bound"}, enabled=True) == "bullish"
    row = rotation_candidate(1, 1, "alpha_amm", None, relative_strength=None, flow_ratio=Decimal("0.1"), volume_rao=5)
    assert row.entry_cost_rao is None
    assert row.advantage_rao is None
    assert row.risk_penalty is None
    assert INPUT_VERSION == "btss-publish-v5"


def test_signal_identity_includes_the_regime_target() -> None:
    from app.strategy.contracts import MarketSnapshot, PortfolioSnapshot, StrategyContext, SubnetIdentity

    identity = SubnetIdentity(1, 1, 0, "alpha_amm", 1, None, "finney", 1, 1, "h", WHEN, None, WHEN, "complete")
    market = MarketSnapshot(1, 1, "h", WHEN, None, WHEN, "pool", None, None, None, None, "complete")
    context = StrategyContext(identity, market, (), (), PortfolioSnapshot(False, False, None), 1, WHEN, "c", INPUT_VERSION)
    other = StrategyContext(
        identity, market, (), (), PortfolioSnapshot(False, False, None), 1, WHEN, "c", INPUT_VERSION, target_strategy="momentum"
    )
    assert decision_id("regime", "0", context) != decision_id("regime", "0", other)


def test_regime_map_config_defaults_off() -> None:
    from pathlib import Path

    from app.config.loader import load_config, project_root

    settings = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    assert settings.strategy_publisher.regime_map_enabled is False
    assert settings.strategy_publisher.regime_map["sideways"] == "range_bound"
    assert settings.strategy_publisher.regime_uncertain_max_abs_t == Decimal("2")
    enabled = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={"BTIS_REGIME_MAP_ENABLED": "true", "BTIS_PAPER_HOLDINGS_ACCOUNT": "paper"},
        env_file=Path("/tmp/btis-no-such-env-file"),
    )
    assert enabled.strategy_publisher.regime_map_enabled is True
    assert enabled.strategy_publisher.holdings_account == "paper"


def test_paper_risk_does_not_stop_a_repeated_buy_and_hold() -> None:
    policy = stored_policy(
        type(
            "Row",
            (),
            {
                "policy_version": "btrs-policy-v2",
                "enforce_reserve": True,
                "require_expiry": True,
                "require_quote": True,
                "require_regime": True,
                "require_correlation": True,
                "require_volatility": True,
                "require_drawdown": True,
                "max_spot_age_blocks": 5,
                "max_drawdown_rao": None,
                "risk_budget": None,
                "stop_distance": None,
            },
        )()
    )
    assert policy.max_open_positions == 3
    assert policy.allow_scale_in is False
    assert policy.version == "btrs-policy-v2"
