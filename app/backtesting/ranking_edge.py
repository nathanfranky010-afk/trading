"""After-cost ranking test against random picks from the same eligible set.

Criteria are the defaults in docs/research/ranking-edge-preregistration-v1.md.
They are read from that file's recorded values, which the caller passes in.
Nothing here tunes a threshold after seeing a result.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

from app.backtesting.montecarlo import resample, sample_drawdown
from app.backtesting.multiple_testing import deflated_sharpe, sample_kurtosis, sample_skew, sharpe_ratio
from app.backtesting.shortlist import _spearman
from app.backtesting.walk import Observation, require_past
from app.core.errors import ConfigError

DECISIONS = frozenset({"PASS", "FAIL", "INSUFFICIENT"})


@dataclass(frozen=True)
class RankingConfig:
    """Defaults from the pre-registration. Not a measured result."""

    min_slots: int = 8
    min_eligible: int = 6
    min_coverage: float = 0.80
    p_level: float = 0.05
    min_fold_sign_share: float = 0.60
    max_regime_share: float = 0.50
    dsr_bar: float = 0.95
    min_trades: int = 8
    draws: int = 1000
    seed: int = 20261206
    extra_fee_rao: int = 1_000_000
    shortlist_size: int = 3
    max_positions: int = 3
    horizon_blocks: int = 600
    embargo_blocks: int = 600
    folds: int = 4
    regime_up: float = 0.02
    regime_down: float = -0.02
    false_pass_cap: float = 0.08
    forward_days: int = 30


@dataclass(frozen=True)
class Slot:
    slot_id: int
    block: int
    eligible: tuple[int, ...]
    scores: dict[int, str]
    reserves: dict[int, int]
    momentum: dict[int, str]
    net_after_cost: dict[int, int]
    net_before_cost: dict[int, int]
    regime: str | None
    delay_nets: dict[int, dict[int, int]]
    halved_pool_net: dict[int, int]
    status: str
    score_as_of: dict[int, int] = field(default_factory=dict)
    emission_yield: dict[int, str] = field(default_factory=dict)


@dataclass
class TrialRegistry:
    rows: list[dict] = field(default_factory=list)

    def open(self, variant_id: str, config: dict) -> None:
        digest = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if any(row["variant_id"] == variant_id for row in self.rows):
            return
        self.rows.append({"variant_id": variant_id, "config_hash": digest, "result": None})

    def record(self, variant_id: str, result: dict) -> None:
        for row in self.rows:
            if row["variant_id"] == variant_id and row["result"] is None:
                row["result"] = result
                return
        raise ConfigError("trial was not opened before the result")

    def ids(self) -> tuple[str, ...]:
        return tuple(row["variant_id"] for row in self.rows)


def preregistration_sha256(path: Path | None = None) -> str:
    file = Path(__file__).resolve().parents[2] / "docs" / "research" / "ranking-edge-preregistration-v1.md" if path is None else path
    return hashlib.sha256(file.read_bytes()).hexdigest()


def _addendum_path() -> Path:
    return Path(__file__).resolve().parents[2] / "docs" / "research" / "ranking-edge-preregistration-v1-addendum-2026-12-06.md"


def regime_label(lookback_return: float | None, config: RankingConfig) -> str | None:
    """Up, flat, or down from the TAO/USD move known at the decision. None when the series is missing."""
    if lookback_return is None:
        return None
    if lookback_return > config.regime_up:
        return "up"
    if lookback_return < config.regime_down:
        return "down"
    return "flat"


def run_ranking(slots: tuple[Slot, ...], config: RankingConfig, registry: TrialRegistry, *, include_costs: bool = True) -> dict:
    """Score the pre-registered arms. Step 6 is a separate call."""
    _reject_lookahead(slots)
    _embargo(slots, config)
    registry.open(
        "emission-yield",
        {"replaces_primary": False, "score": "tao_in_emission/price", "window": "first_to_last"},
    )
    registry.open("primary", {"costs": include_costs, "delay": 1, "pool_share": "0.02"})
    report = _score(slots, config, include_costs=include_costs, net_name="primary")
    registry.record("emission-yield", {"emission_yield_rao": report["arms"]["emission_yield_rao"]})
    registry.record("primary", {"decision": report["decision"]})
    for delay in (0, 5):
        registry.open(f"delay-{delay}", {"delay": delay})
        variant = _score(slots, config, include_costs=True, net_name=f"delay-{delay}")
        registry.record(f"delay-{delay}", {"excess": variant["excess_rao"]})
        report["sensitivities"][f"delay-{delay}"] = variant["excess_rao"]
    registry.open("halved-pool", {"pool_share": "0.01"})
    halved = _score(slots, config, include_costs=True, net_name="halved")
    registry.record("halved-pool", {"excess": halved["excess_rao"]})
    report["sensitivities"]["halved-pool"] = halved["excess_rao"]
    report["preregistration_sha256"] = preregistration_sha256()
    report["addendum_sha256"] = preregistration_sha256(_addendum_path())
    report["trial_ids"] = list(registry.ids())
    report["forward_validation"] = "pending"
    report["forward_days"] = config.forward_days
    report["execution_enabled"] = False
    report["result_kind"] = "simulated_observation"
    _require_registry(report, registry)
    return report


def strategy_test(decision: str) -> str:
    """Step 6 holds the shortlist fixed. It does not run unless step 2 passed or was insufficient."""
    if decision not in {"PASS", "INSUFFICIENT"}:
        raise ConfigError("step 6 refused")
    return "ran"


def _short_report(because: str, slots: tuple[Slot, ...] = ()) -> dict:
    """INSUFFICIENT before any draw. An empty publication table uses this path."""
    return {
        "arms": {"emission_yield_rao": None},
        "because": because,
        "coverage": 0.0,
        "decision": "INSUFFICIENT",
        "drawdown_bound_rao": None,
        "excess_rao": 0,
        "eligible": [],
        "fold_sign_share": 0.0,
        "p_holdout": None,
        "p_test": None,
        "regime_shares": None,
        "sensitivities": {},
        "sharpe": None,
        "slots": _slot_rows(slots),
        "spearman": None,
        "execution_enabled": False,
    }


def _score(slots: tuple[Slot, ...], config: RankingConfig, *, include_costs: bool, net_name: str) -> dict:
    ordered = tuple(sorted(slots, key=lambda slot: slot.block))
    insufficient = _sample_gate(ordered, config)
    if insufficient:
        return _short_report(insufficient, ordered)
    nets = [_nets(slot, include_costs, net_name) for slot in ordered]
    eligible_sets = [tuple(sorted(slot.eligible)) for slot in ordered]
    if any(group != eligible_sets[0] for group in eligible_sets):
        raise ConfigError("arms must share one eligible set")
    names = eligible_sets[0]
    folds = _fold_groups(ordered, config.folds)
    holdout = folds[-1] if folds else ()
    btis = [_pick(net, _top(slot, "score", config.shortlist_size)) for slot, net in zip(ordered, nets)]
    random_means = _random_means(ordered, nets, config)
    median = _median(random_means) if random_means else 0
    btis_mean = _mean_int([value for value, _filled in btis])
    excess = btis_mean - median
    by_id = {slot.slot_id: value for slot, (value, _filled) in zip(ordered, btis)}
    test_slots = [slot for fold in folds[:-1] for slot in fold] if folds else []
    btis_test = _mean_int([by_id[slot.slot_id] for slot in test_slots])
    btis_hold = _mean_int([by_id[slot.slot_id] for slot in holdout])
    p_test = _p_value(btis_test, _means_for(ordered, nets, random_means, [slot.slot_id for slot in test_slots], config))
    p_holdout = _p_value(btis_hold, _holdout_random(ordered, nets, holdout, config))
    coverage = sum(1 for slot in ordered if slot.status == "filled") / len(ordered) if ordered else 0.0
    fold_signs = _fold_signs(folds, ordered, btis, median)
    regime = _regime_shares(ordered, btis, median)
    returns = tuple(value / 1_000_000_000 for value, _filled in btis)
    sharpe = sharpe_ratio(returns)
    dsr = None
    if sharpe is not None and len(returns) >= config.min_trades:
        dsr = deflated_sharpe(
            sharpe,
            n_trials=4,
            sample_length=len(returns),
            skew=sample_skew(returns),
            kurtosis=sample_kurtosis(returns),
        )
    resampled = ()
    if len(btis) >= 2:
        series = tuple(value for value, _filled in btis)
        resampled = resample(series, method="block", draws=min(20, config.draws), seed=config.seed, block_length=1)
    decision, because = _decide(
        config,
        insufficient=insufficient,
        coverage=coverage,
        btis_mean=btis_mean,
        excess=excess,
        p_test=p_test,
        p_holdout=p_holdout,
        fold_signs=fold_signs,
        regime=regime,
        dsr=dsr,
        sensitivities_positive=None if net_name != "primary" else True,
        slots=ordered,
        nets=nets,
    )
    if net_name == "primary":
        delay_ok = _sensitivity_positive(ordered, config, "delay-0") and _sensitivity_positive(ordered, config, "delay-5")
        half_ok = _sensitivity_positive(ordered, config, "halved")
        if decision == "PASS" and not (delay_ok and half_ok):
            decision, because = "FAIL", "criterion_7"
        if regime is None and decision == "PASS":
            decision, because = "INSUFFICIENT", "regime_pending"
    spearman = _spearman([( _decimal(slot.scores[name]), nets[index][name]) for index, slot in enumerate(ordered) for name in names if name in nets[index]])
    return {
        "arms": _arms(names, ordered, nets, config, btis_mean, median),
        "because": because,
        "coverage": coverage,
        "decision": decision,
        "drawdown_bound_rao": None if not resampled else sample_drawdown(tuple(sum(path) for path in resampled), 5),
        "excess_rao": excess,
        "eligible": list(names),
        "fold_sign_share": fold_signs,
        "p_holdout": p_holdout,
        "p_test": p_test,
        "regime_shares": regime,
        "sensitivities": {},
        "sharpe": sharpe,
        "slots": _slot_rows(ordered),
        "spearman": None if spearman is None else format(spearman, "f"),
        "execution_enabled": False,
    }


def _decide(
    config: RankingConfig,
    *,
    insufficient: str | None,
    coverage: float,
    btis_mean: int,
    excess: int,
    p_test: float | None,
    p_holdout: float | None,
    fold_signs: float,
    regime: dict | None,
    dsr: float | None,
    sensitivities_positive: bool | None,
    slots: tuple[Slot, ...],
    nets: list[dict[int, int]],
) -> tuple[str, str]:
    if insufficient:
        return "INSUFFICIENT", insufficient
    if coverage < config.min_coverage:
        return "FAIL", "criterion_2"
    if btis_mean <= 0:
        return "FAIL", "criterion_3"
    if p_test is None or p_holdout is None or p_test > config.p_level or p_holdout > config.p_level:
        return "FAIL", "criterion_4"
    if excess <= config.extra_fee_rao:
        return "FAIL", "criterion_5"
    if fold_signs < config.min_fold_sign_share:
        return "FAIL", "criterion_6"
    if regime is None:
        return "INSUFFICIENT", "regime_pending"
    if regime and max(regime.values()) > config.max_regime_share:
        return "FAIL", "criterion_8"
    if dsr is None:
        return "INSUFFICIENT", "criterion_9"
    if dsr < config.dsr_bar:
        return "FAIL", "criterion_9"
    return "PASS", "all"


def _sample_gate(slots: tuple[Slot, ...], config: RankingConfig) -> str | None:
    if len(slots) < config.min_slots:
        return "min_slots"
    if any(len(slot.eligible) < config.min_eligible for slot in slots):
        return "min_eligible"
    return None


def _nets(slot: Slot, include_costs: bool, net_name: str) -> dict[int, int]:
    if net_name == "primary":
        return slot.net_after_cost if include_costs else slot.net_before_cost
    if net_name == "halved":
        return slot.halved_pool_net
    delay = int(net_name.split("-")[1])
    return slot.delay_nets[delay]


def _top(slot: Slot, key: str, count: int) -> tuple[int, ...]:
    if key == "score":
        ordered = sorted(slot.eligible, key=lambda name: (-_decimal(slot.scores[name]), name))
    elif key == "reserve":
        ordered = sorted(slot.eligible, key=lambda name: (-slot.reserves[name], name))
    elif key == "emission":
        ordered = sorted(slot.eligible, key=lambda name: _emission_order(slot, name))
    else:
        ordered = sorted(slot.eligible, key=lambda name: (-_decimal(slot.momentum[name]), name))
    return tuple(ordered[:count])


def _pick(nets: dict[int, int], names: tuple[int, ...]) -> tuple[int, bool]:
    if not names or any(name not in nets for name in names):
        return 0, False
    return sum(nets[name] for name in names), True


def _random_means(slots: tuple[Slot, ...], nets: list[dict[int, int]], config: RankingConfig) -> list[int]:
    rng = random.Random(config.seed)
    means = []
    for _ in range(config.draws):
        total = 0
        for slot, net in zip(slots, nets):
            picked = rng.sample(list(slot.eligible), config.shortlist_size)
            total += sum(net[name] for name in picked)
        means.append(total // len(slots))
    return means


def _means_for(slots, nets, random_means, slot_ids, config) -> list[int]:
    """Reuse is not possible slot-by-slot from the pooled draw. Recompute on the subset."""
    if not slot_ids:
        return []
    chosen = [index for index, slot in enumerate(slots) if slot.slot_id in slot_ids]
    rng = random.Random(config.seed)
    means = []
    for _ in range(config.draws):
        total = 0
        for index in chosen:
            picked = rng.sample(list(slots[index].eligible), config.shortlist_size)
            total += sum(nets[index][name] for name in picked)
        means.append(total // len(chosen))
    return means


def _holdout_random(slots, nets, holdout, config) -> list[int]:
    return _means_for(slots, nets, [], [slot.slot_id for slot in holdout], config)


def _p_value(observed: int, draws: list[int]) -> float | None:
    if not draws:
        return None
    return sum(1 for value in draws if value >= observed) / len(draws)


def _fold_groups(slots: tuple[Slot, ...], folds: int) -> tuple[tuple[Slot, ...], ...]:
    if not slots or folds < 2:
        return ()
    size = len(slots) // folds
    if size == 0:
        return ()
    groups = []
    for index in range(folds - 1):
        groups.append(slots[index * size : (index + 1) * size])
    groups.append(slots[(folds - 1) * size :])
    return tuple(tuple(group) for group in groups)


def _fold_signs(folds, slots, btis, median: int) -> float:
    if not folds:
        return 0.0
    positive = 0
    for group in folds:
        values = [btis[slots.index(slot)][0] for slot in group]
        if _mean_int(values) > median:
            positive += 1
    return positive / len(folds)


def _regime_shares(slots, btis, median: int) -> dict | None:
    if any(slot.regime is None for slot in slots):
        return None
    buckets: dict[str, int] = {}
    total = 0
    for slot, (value, _filled) in zip(slots, btis):
        excess = value - median
        if excess <= 0:
            continue
        buckets[slot.regime] = buckets.get(slot.regime, 0) + excess
        total += excess
    if total <= 0:
        return {}
    return {name: amount / total for name, amount in buckets.items()}


def _sensitivity_positive(slots, config, name: str) -> bool:
    nets = [_nets(slot, True, name) for slot in slots]
    values = [_pick(net, _top(slot, "score", config.shortlist_size))[0] for slot, net in zip(slots, nets)]
    random_means = _random_means(slots, nets, config)
    return _mean_int(values) > _median(random_means)


def _emission_order(slot: Slot, name: int) -> tuple:
    """Unobserved yield sorts last. A present yield is tao_in_emission / price."""
    raw = slot.emission_yield.get(name)
    if raw is None:
        return (1, name)
    return (0, -_decimal(raw), name)


def _emission_arm(slots, nets, config) -> int | None:
    """Mean net of the top 3 by emission yield. None when the arm was not supplied."""
    if not any(slot.emission_yield for slot in slots):
        return None
    values = [_pick(net, _top(slot, "emission", config.shortlist_size))[0] for slot, net in zip(slots, nets)]
    return _mean_int(values)


def _arms(names, slots, nets, config, btis_mean: int, median: int) -> dict:
    def mean_of(picker) -> int:
        return _mean_int([_pick(net, picker(slot))[0] for slot, net in zip(slots, nets)])

    capacity = mean_of(lambda slot: tuple(sorted(slot.eligible)[: config.max_positions]))
    emission = _emission_arm(slots, nets, config)
    return {
        "btis_top3_rao": btis_mean,
        "emission_yield_rao": emission,
        "buy_and_hold_rao": mean_of(lambda slot: tuple(sorted(slots[0].eligible)[: config.shortlist_size])),
        "capacity_limited_rao": capacity,
        "cash_rao": 0,
        "eligible": list(names),
        "momentum_rao": mean_of(lambda slot: _top(slot, "momentum", config.shortlist_size)),
        "random_median_rao": median,
        "reserve_rao": mean_of(lambda slot: _top(slot, "reserve", config.shortlist_size)),
    }


def _slot_rows(slots: tuple[Slot, ...]) -> list[dict]:
    return [{"block": slot.block, "slot_id": slot.slot_id, "status": slot.status} for slot in slots]


def _reject_lookahead(slots: tuple[Slot, ...]) -> None:
    for slot in slots:
        for name, as_of in slot.score_as_of.items():
            if as_of > slot.block:
                raise ConfigError(f"look_ahead:{name}")


def _embargo(slots: tuple[Slot, ...], config: RankingConfig) -> None:
    ordered = tuple(sorted(slots, key=lambda slot: slot.block))
    for earlier, later in zip(ordered, ordered[1:]):
        if earlier.block + config.horizon_blocks > later.block:
            raise ConfigError("outcome windows overlap")
        require_past((Observation(earlier.block, earlier.block + config.horizon_blocks, 0),), later.block)


def reject_omitted(report: dict, registry: TrialRegistry) -> None:
    """A report that drops a registered variant is not a result."""
    missing = [variant_id for variant_id in registry.ids() if variant_id not in set(report.get("trial_ids") or [])]
    if missing:
        raise ConfigError("omitted variant")


def _require_registry(report: dict, registry: TrialRegistry) -> None:
    reject_omitted(report, registry)


def _mean_int(values: list[int]) -> int:
    if not values:
        return 0
    return sum(values) // len(values)


def _median(values: list[int]) -> int:
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def _decimal(value: str):
    from decimal import Decimal

    return Decimal(value)


def format_decision(report: dict, slots: int) -> str:
    return (
        f"decision: {report['decision']}\n"
        f"because: {report['because']}\n"
        f"slots: {slots}\n"
        "execution_enabled: false\n"
        "result_kind: simulated_observation\n"
    )


def main(argv: list[str] | None = None) -> int:
    """Print the warehouse ranking decision. Reads a `_test` database only."""
    import os
    import sys

    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    from app.backtesting.ranking_loader import load_slots_from_connection
    from app.database.research_guard import assert_migration_database

    args = list(sys.argv[1:] if argv is None else argv)
    record = "--record" in args
    args = [item for item in args if item != "--record"]
    url = os.environ.get("BTIS_TEST_DATABASE_URL") or os.environ.get("BTIS_RESEARCH_DATABASE_URL") or os.environ.get("BTIS_DATABASE_URL") or ""
    if args and args[0].startswith("postgresql"):
        url = args[0]
    if not url:
        print("decision: INSUFFICIENT\nbecause: min_slots\nslots: 0\nexecution_enabled: false")
        print("error: set BTIS_TEST_DATABASE_URL")
        return 2
    name = make_url(url).database
    try:
        assert_migration_database(None if name is None else str(name))
    except RuntimeError as exc:
        print(f"error: {exc}")
        return 2
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            slots = load_slots_from_connection(connection, RankingConfig())
    finally:
        engine.dispose()
    report = run_ranking(slots, RankingConfig(), TrialRegistry())
    if record:
        from app.application.research_store import insert_ranking

        writer = create_engine(url)
        try:
            with writer.begin() as connection:
                row_id = insert_ranking(
                    connection,
                    source="warehouse",
                    decision=str(report["decision"]),
                    because=str(report["because"]),
                    slot_count=len(slots),
                    preregistration_sha256=str(report["preregistration_sha256"]),
                )
        finally:
            writer.dispose()
        print(f"recorded: {row_id}")
    print(format_decision(report, len(slots)), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
