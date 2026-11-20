"""The replay clock is ordered, resumable, and does not show the current bar early."""

from datetime import datetime, timedelta, timezone

import pytest

from app.backtesting.replay.clock import ClockSample, TimedBar, TimedEvent, run_replay
from app.backtesting.validation.preflight import BlockSample, LifecycleSample
from app.core.errors import ConfigError
from app.strategy.contracts import FeatureSnapshot, StrategyDecision

WHEN = datetime(2026, 11, 19, tzinfo=timezone.utc)


class Probe:
    name = "probe"
    version = "1"

    def validate_config(self, config: dict[str, object]) -> str:
        if config:
            raise ConfigError("probe accepts no parameters")
        return "config-empty"

    def evaluate(self, context: object) -> StrategyDecision:
        return StrategyDecision(
            action="HOLD",
            reasons=(str(len(context.candles)), str(len(context.features))),  # type: ignore[attr-defined]
            factors=(),
            blocked_reason=None,
        )


def _block(number: int, spec: int = 491, finalized: bool = True) -> BlockSample:
    return BlockSample(
        number,
        f"0x{number:04x}",
        None if number == 10 else f"0x{number - 1:04x}",
        WHEN + timedelta(seconds=12 * (number - 10)),
        spec,
        finalized,
    )


def _event(extrinsic: int, index: int, at: datetime) -> TimedEvent:
    return TimedEvent(10, extrinsic, index, at, at, at, "StakeAdded")


def _sample() -> ClockSample:
    early = WHEN
    later = WHEN + timedelta(seconds=1)
    bar_time = WHEN + timedelta(seconds=2)
    return ClockSample(
        blocks=(_block(11), _block(10)),
        events=(
            _event(1, 0, later),
            _event(0, 1, early),
        ),
        bars=(TimedBar(1, 10, "execution", bar_time, bar_time, bar_time),),
        features=(
            FeatureSnapshot(1, "spot", None, 10, "v0", later, later, "pool", "incomplete"),
        ),
        lifecycles=(LifecycleSample(1, 7, 10, None, "alpha_amm"),),
    )


def _run(sample: ClockSample, **kwargs: object):
    return run_replay(sample, Probe(), {}, "config-empty", seed=7, **kwargs)  # type: ignore[arg-type]


def test_shuffled_inputs_have_one_order_and_hide_the_open_bar() -> None:
    first = _run(_sample())
    second = run_replay(_sample(), Probe(), {}, "config-empty", seed=9)
    assert [(step.kind, step.block_number, step.extrinsic_index, step.event_index) for step in first.steps] == [
        ("spec", 10, None, None),
        ("lifecycle_open", 10, None, 1),
        ("event", 10, 0, 1),
        ("event", 10, 1, 0),
        ("bar", 10, None, None),
    ]
    assert first.steps == second.steps
    assert first.intents == second.intents
    assert first.seed == 7
    assert second.seed == 9
    explanations = [intent.explanation for intent in first.intents]
    assert explanations == [("0", "0"), ("0", "1"), ("1", "1")]
    assert all(intent.execution_enabled is False for intent in first.intents)
    assert all(intent.requested_size_rao is None for intent in first.intents)


def test_a_gap_is_empty_and_a_short_sample_stays_partial() -> None:
    sample = ClockSample(
        blocks=(_block(10), _block(12)),
        lifecycles=(LifecycleSample(1, 7, 10, None, "alpha_amm"),),
        until_block=13,
    )
    result = _run(sample)
    gaps = [step for step in result.steps if step.kind == "gap"]
    assert [(step.gap_start, step.gap_end) for step in gaps] == [(11, 11), (13, 13)]
    assert result.status == "partial"
    assert result.intents == ()


def test_checkpoint_resume_matches_one_pass() -> None:
    sample = _sample()
    full = _run(sample)
    calls = {"n": 0}

    def cancel() -> bool:
        calls["n"] += 1
        return calls["n"] > 1

    stopped = _run(sample, cancel=cancel)
    assert stopped.status == "cancelled"
    assert stopped.checkpoint is not None
    rest = _run(sample, resume=stopped.checkpoint)
    assert stopped.steps + rest.steps == full.steps
    assert stopped.intents + rest.intents == full.intents


def test_a_late_event_is_not_replayed_and_a_new_spec_is_not_evaluated() -> None:
    late = _sample()
    late_event = TimedEvent(10, 2, 0, WHEN, WHEN, WHEN + timedelta(seconds=5), "StakeAdded")
    sample = ClockSample(
        blocks=late.blocks,
        events=late.events + (late_event,),
        bars=late.bars,
        features=late.features,
        lifecycles=late.lifecycles,
    )
    result = _run(sample)
    assert "late_event" in result.warnings
    assert [step.extrinsic_index for step in result.steps if step.kind == "event"] == [0, 1]
    foreign = ClockSample(blocks=(_block(10, spec=492),), lifecycles=late.lifecycles)
    skipped = _run(foreign)
    assert skipped.intents == ()
    assert skipped.steps[0].spec_version == 492


def test_config_hash_is_checked_before_any_step() -> None:
    with pytest.raises(ConfigError, match="config hash"):
        run_replay(_sample(), Probe(), {}, "other", seed=7)
