"""Shared strategy inputs match the per-strategy rebuild, including rotation."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from app.strategy.contracts import RegimeObservation, decision_id
from app.strategy.coverage import BAR
from app.strategy.inputs import contiguous_window
from app.strategy.publish import _History, _decision_context, _rotation_universe, _subnet_frame, research_registry

WHEN = datetime(2026, 12, 1, tzinfo=timezone.utc)
BARS = (12, 30)


def test_shared_inputs_match_rebuilding_every_strategy(monkeypatch) -> None:
    calls = {"n": 0}
    from app.strategy import coverage

    real = coverage.closed_starts

    def counted(observed, as_of):
        calls["n"] += 1
        return real(observed, as_of)

    monkeypatch.setattr("app.strategy.publish.closed_starts", counted)
    registry = research_registry()
    lifecycles, history, rotation = _world()
    rebuilt_calls = 0
    shared_calls = 0
    for bars in BARS:
        block = _block(bars)
        calls["n"] = 0
        rebuilt = _signals(registry, lifecycles, history, block, rotation, share=False)
        rebuilt_calls += calls["n"]
        calls["n"] = 0
        shared = _signals(registry, lifecycles, history, block, rotation, share=True)
        shared_calls += calls["n"]
        assert shared == rebuilt
        assert shared
        assert any(row[0] == "rotation" and row[3] for row in shared)
    assert shared_calls == len(BARS) * len(lifecycles)
    assert rebuilt_calls > shared_calls * len(registry._entries)


def test_a_strategy_window_does_not_change_the_shared_series() -> None:
    lifecycles, history, _rotation = _world()
    block = _block(BARS[-1])
    frame = _subnet_frame(
        lifecycles[0].id,
        history,
        block,
        regime_map={},
        regime_map_enabled=False,
        regime_uncertain_max_abs_t=Decimal("2"),
        market_trades=(),
    )
    original = frame.closes_rao
    context = _decision_context(
        lifecycles[0],
        block,
        history.pools[lifecycles[0].id],
        "hash",
        history,
        frame=frame,
        rotation_candidates=(),
    )
    closes, volumes, bars = contiguous_window(context.closes_rao, context.volumes_rao, context.candles, 5)
    windowed = replace(context, closes_rao=closes, volumes_rao=volumes, candles=bars)
    assert frame.closes_rao == original
    assert windowed.closes_rao != context.closes_rao
    assert context.closes_rao == original


def _signals(registry, lifecycles, history, block, rotation, *, share: bool) -> list[tuple]:
    frames = {
        lifecycle.id: _subnet_frame(
            lifecycle.id,
            history,
            block,
            regime_map={},
            regime_map_enabled=False,
            regime_uncertain_max_abs_t=Decimal("2"),
            market_trades=(),
        )
        for lifecycle in lifecycles
    }
    shared_rotation = _rotation_universe(lifecycles, history, block, rotation, frames) if share else None
    found = []
    for name in sorted(registry._entries):
        strategy = registry._entries[name].strategy
        config_hash = strategy.validate_config({})
        for lifecycle in lifecycles:
            context = _decision_context(
                lifecycle,
                block,
                history.pools[lifecycle.id],
                config_hash,
                history,
                rotation=rotation,
                universe=lifecycles,
                frame=frames[lifecycle.id] if share else None,
                rotation_candidates=shared_rotation,
            )
            if name in {"momentum", "mean_reversion"} and strategy.lookback > 0:
                closes, volumes, bars = contiguous_window(
                    context.closes_rao, context.volumes_rao, context.candles, strategy.lookback
                )
                context = replace(context, closes_rao=closes, volumes_rao=volumes, candles=bars)
            if name == "rotation":
                context = replace(context, evaluation_interval=strategy.interval)
            signal = registry.evaluate_one(name, {}, context)
            decision = None if signal is None else signal.decision
            found.append(
                (
                    name,
                    lifecycle.id,
                    None if signal is None else signal.signal_id,
                    None if decision is None else decision.action,
                    None if decision is None else decision.reasons,
                    None if decision is None else tuple((factor.name, factor.value) for factor in decision.factors),
                    _rotation_view(context.rotation_candidates),
                    decision_id(name, strategy.version, context) if signal is not None else None,
                )
            )
    return found


def _rotation_view(rows) -> tuple:
    return tuple(
        (
            row.lifecycle_id,
            row.netuid,
            row.relative_strength,
            row.flow_ratio,
            row.volume_rao,
            row.entry_cost_rao,
            row.exit_cost_rao,
            row.advantage_rao,
            row.risk_penalty,
        )
        for row in rows
    )


def _world():
    lifecycles = []
    candles = {}
    flows = {}
    regimes = {}
    opening = {}
    pools = {}
    for index in range(3):
        lifecycle = SimpleNamespace(
            id=index + 1,
            netuid=index + 10,
            market_kind="alpha_amm",
            ended_block=None,
            mechanism=1,
            registered_at_block=1,
        )
        lifecycles.append(lifecycle)
        spot = {}
        flow = {}
        for step in range(40):
            start = WHEN + step * BAR
            price = Decimal(1_000 + index * 50 + step)
            spot[start] = SimpleNamespace(close_price_rao=price, high_price_rao=price + 2, low_price_rao=price - 2)
            flow[start] = SimpleNamespace(
                user_net_tao_rao=Decimal(10 + index),
                user_buy_tao_rao=Decimal(4),
                user_sell_tao_rao=Decimal(1),
                reserve_delta_tao_rao=Decimal(0),
            )
        candles[lifecycle.id] = spot
        flows[(lifecycle.id, "5m")] = flow
        regimes[lifecycle.id] = (
            RegimeObservation(block_number=80, label="sideways", confidence=Decimal("1"), quality="complete"),
        )
        opening[lifecycle.id] = 1_000_000_000
        pools[lifecycle.id] = SimpleNamespace(
            spot_price_rao=Decimal(1_000 + index),
            tao_reserve_rao=Decimal(1_000_000_000_000),
            alpha_reserve_rao=Decimal(1_000_000_000_000),
            fee_rate=33,
        )
    history = _History(pools, candles, flows, {}, regimes, opening)
    rotation = {lifecycle.id: (100, 40, 60, Decimal("0.01")) for lifecycle in lifecycles}
    return lifecycles, history, rotation


def _block(closed_bars: int):
    return SimpleNamespace(
        block_number=100 + closed_bars,
        block_time=WHEN + closed_bars * BAR + timedelta(seconds=1),
        block_hash="fixture",
        spec_version=493,
    )
