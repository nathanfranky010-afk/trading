"""Ranking-edge decision on a planted fixture, a noise fixture, and the cost flip."""

from __future__ import annotations

from app.application.chain_settings import load_chain_catalog
from app.application.fixture_book import FixtureBook
from app.application.research_replay import replay
from app.backtesting.metrics import ClosedTrade, EquityPoint, capacity_by_size, measure
from app.backtesting.ranking_edge import (
    RankingConfig,
    Slot,
    TrialRegistry,
    regime_label,
    reject_omitted,
    run_ranking,
    strategy_test,
)
from app.backtesting.walk import Observation, require_past
from app.core.errors import ConfigError
from tests.test_research_replay import _manifest

RAO = 1_000_000_000
UNIT = 100_000_000
CATALOG = load_chain_catalog()


def test_planted_score_passes_and_noise_does_not() -> None:
    planted = run_ranking(_slots(_planted_net), RankingConfig(), TrialRegistry())
    assert planted["decision"] == "PASS"
    assert planted["because"] == "all"
    assert planted["forward_validation"] == "pending"
    assert planted["forward_days"] == 30
    assert planted["execution_enabled"] is False
    assert planted["result_kind"] == "simulated_observation"
    assert set(planted["eligible"]) == set(range(1, 9))
    assert planted["arms"]["cash_rao"] == 0
    assert planted["arms"]["btis_top3_rao"] > planted["arms"]["random_median_rao"]
    statuses = [row["status"] for row in planted["slots"]]
    assert len(statuses) == 8
    assert statuses.count("filled") / len(statuses) >= 0.80
    again = run_ranking(_slots(_planted_net), RankingConfig(), TrialRegistry())
    assert again["decision"] == planted["decision"]
    assert again["excess_rao"] == planted["excess_rao"]
    assert again["preregistration_sha256"] == planted["preregistration_sha256"]
    passes = 0
    for seed in range(200):
        noise = run_ranking(_slots(lambda name, slot, chosen=seed: -UNIT - ((chosen * 17 + name + slot) % 1000)), RankingConfig(seed=seed), TrialRegistry())
        passes += 1 if noise["decision"] == "PASS" else 0
    assert passes / 200 <= RankingConfig().false_pass_cap
    assert strategy_test(planted["decision"]) == "ran"
    try:
        strategy_test("FAIL")
    except ConfigError as exc:
        assert "step 6" in str(exc)
    else:
        raise AssertionError("step 6 ran")


def test_costs_flip_the_decision_and_small_samples_are_insufficient() -> None:
    before = run_ranking(_slots(_planted_net, costs="before"), RankingConfig(), TrialRegistry(), include_costs=False)
    after = run_ranking(_slots(_costly_net, costs="after"), RankingConfig(), TrialRegistry(), include_costs=True)
    assert before["decision"] == "PASS"
    assert after["decision"] == "FAIL"
    assert after["because"] == "criterion_3"
    small = run_ranking(_slots(_planted_net)[:3], RankingConfig(), TrialRegistry())
    assert small["decision"] == "INSUFFICIENT"
    assert small["because"] == "min_slots"


def test_lookahead_and_overlapping_windows_are_rejected() -> None:
    slots = _slots(_planted_net)
    leaked = slots[0]
    bad = Slot(**{**leaked.__dict__, "score_as_of": {name: leaked.block + 1 for name in leaked.eligible}})
    try:
        run_ranking((bad,) + slots[1:], RankingConfig(), TrialRegistry())
    except ConfigError as exc:
        assert "look_ahead" in str(exc)
    else:
        raise AssertionError("leaky score")
    crowded = []
    for index, slot in enumerate(slots):
        block = 10_000 + index * 10
        crowded.append(
            Slot(**{**slot.__dict__, "block": block, "score_as_of": {name: block for name in slot.eligible}})
        )
    try:
        run_ranking(tuple(crowded), RankingConfig(), TrialRegistry())
    except ConfigError as exc:
        assert "overlap" in str(exc) or "future" in str(exc)
    else:
        raise AssertionError("overlap")
    try:
        require_past((Observation(1, 700, 0),), 600)
    except ConfigError as exc:
        assert "future" in str(exc)
    else:
        raise AssertionError("purge")


def test_registry_rejects_a_missing_variant() -> None:
    registry = TrialRegistry()
    report = run_ranking(_slots(_planted_net), RankingConfig(), registry)
    broken = dict(report)
    broken["trial_ids"] = list(report["trial_ids"][:-1])
    try:
        reject_omitted(broken, registry)
    except ConfigError as exc:
        assert "omitted" in str(exc)
    else:
        raise AssertionError("omitted variant")


def test_same_universe_and_regime_concentration() -> None:
    report = run_ranking(_slots(_planted_net), RankingConfig(), TrialRegistry())
    assert report["arms"]["eligible"] == report["eligible"]
    concentrated = _slots(_planted_net, regime="up")
    result = run_ranking(concentrated, RankingConfig(), TrialRegistry())
    assert result["decision"] == "FAIL"
    assert result["because"] == "criterion_8"
    assert regime_label(None, RankingConfig()) is None
    assert regime_label(0.05, RankingConfig()) == "up"
    assert regime_label(0.0, RankingConfig()) == "flat"
    assert regime_label(-0.05, RankingConfig()) == "down"


def test_metrics_match_a_hand_count() -> None:
    points = (EquityPoint(0, 100), EquityPoint(10, 110), EquityPoint(20, 106))
    trades = (ClosedTrade(1, 10, fee_tao_rao=1), ClosedTrade(2, -4, fee_tao_rao=1))
    report = measure(points, trades, traded_tao_rao=14, exposed_blocks=10)
    assert report.win_rate == 1 / 2 or report.win_rate == __import__("decimal").Decimal("0.5")
    assert report.average_win_tao_rao == 10
    assert report.average_loss_tao_rao == -4
    assert report.max_drawdown_tao_rao == 4
    assert report.turnover is not None
    assert capacity_by_size({RAO: 5, 10 * RAO: 1, 100 * RAO: -3}) == 10 * RAO


def test_quote_difference_from_the_replay_is_the_recorded_net() -> None:
    assert _replay_pnl(UNIT) == UNIT


def _replay_pnl(extra: int) -> int:
    size = RAO
    block = 8200
    data = {
        "lifecycles": [
            {
                "end_reason": None,
                "ended_block": None,
                "first_seen_block": 1,
                "lifecycle_id": 11,
                "market_kind": "alpha_amm",
                "netuid": 11,
            }
        ],
        "network": "finney",
        "pools": [
            {"block_number": block, "lifecycle_id": 11, "spot_price_rao": 5 * RAO, "tao_reserve_rao": 200 * RAO},
            {"block_number": block + 5, "lifecycle_id": 11, "spot_price_rao": 5 * RAO, "tao_reserve_rao": 200 * RAO},
        ],
        "publication_meta": {
            "chain_settings_version": "chain-settings-v1",
            "config_version": "research-snapshot-v1",
            "dataset_revision": "synthetic",
            "published_at": "2026-12-06T00:00:00+00:00",
            "rule_version": "btas-score-pctrank-v1",
            "watermarks": {},
        },
        "publications": [],
        "quotes": [
            {"block_number": block, "direction": "tao_to_alpha", "fee_rao": 1, "lifecycle_id": 11, "output_rao": size, "size_rao": size, "slippage_rao": 0},
            {"block_number": block, "direction": "alpha_to_tao", "fee_rao": 1, "lifecycle_id": 11, "output_rao": size + extra, "size_rao": size, "slippage_rao": 0},
            {"block_number": block + 5, "direction": "alpha_to_tao", "fee_rao": 1, "lifecycle_id": 11, "output_rao": size + extra, "size_rao": size, "slippage_rao": 0},
        ],
        "spot_bars": [],
    }
    report = replay(FixtureBook(data, CATALOG), _manifest(horizon_blocks=5, orders=[{"decision_block": block, "lifecycle_id": 11}]))
    return report["ending_cash_rao"] - 100 * RAO


def _planted_net(name: int, slot_id: int) -> int:
    base = getattr(_planted_net, "base", None)
    if base is None:
        base = _replay_pnl(0)
        setattr(_planted_net, "base", base)
    return int(base) + (name - 4) * UNIT + slot_id * 1_000


def _costly_net(name: int, slot_id: int) -> int:
    return -UNIT


def _slots(net, *, costs: str = "planted", regime: str | None = None) -> tuple[Slot, ...]:
    labels = ("up", "down", "flat", "up", "down", "flat", "up", "down")
    rows = []
    for index in range(8):
        block = 20_000 + index * 1_200
        names = tuple(range(1, 9))
        after = {name: net(name, index) for name in names}
        before = {name: (name - 4) * UNIT + index * 1_000 for name in names}
        if costs == "before":
            after, before = before, after
        chosen_regime = regime if regime is not None else labels[index]
        rows.append(
            Slot(
                slot_id=index,
                block=block,
                eligible=names,
                scores={name: str(name * 10) for name in names},
                reserves={name: name * RAO for name in names},
                momentum={name: str(name) for name in names},
                net_after_cost=after,
                net_before_cost=before,
                regime=chosen_regime,
                delay_nets={0: after, 1: after, 5: after},
                halved_pool_net=after,
                status="filled",
                score_as_of={name: block for name in names},
            )
        )
    return tuple(rows)
