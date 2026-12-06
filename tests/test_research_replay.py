"""Paper replay costs, limits, kill rule, and deregistration on the synthetic fixture."""

from __future__ import annotations

import copy

from app.analytics.scoring import SCORE_VERSION
from app.application.chain_settings import load_chain_catalog
from app.application.fixture_book import FixtureBook
from app.application.research_replay import ReplayState, clear_kill, manifest_checksum, replay
from tests.fixtures.market.generate_fixture import PIN, build_fixture

RAO = 1_000_000_000


def _book(data: dict | None = None) -> FixtureBook:
    return FixtureBook(data or build_fixture(), load_chain_catalog())


def _manifest(**overrides) -> dict:
    base = {
        "chain_reserve_multiple": 1000,
        "fee_rate_setting": None,
        "fill_delay_blocks": 0,
        "horizon_blocks": 5,
        "kill_consecutive_losses": 3,
        "kill_drawdown_rao": 10 * RAO,
        "kill_flatten": False,
        "max_adverse_move": "0.02",
        "max_exit_impact": "0.05",
        "max_open_positions": 3,
        "max_pool_share": "0.02",
        "max_round_trip_impact": "0.05",
        "max_subnet_share": "0.34",
        "max_total_exposure": "0.90",
        "min_cash_rao": RAO,
        "min_stake_rao": 2_000_000,
        "orders": [{"decision_block": PIN, "lifecycle_id": 11}],
        "policy_version": "btrs-policy-v3",
        "risk_budget": "0.01",
        "run_id": "replay-1",
        "score_version": SCORE_VERSION,
        "starting_tao_rao": 100 * RAO,
        "stop_distance": "0.05",
        "strategy_name": "momentum",
        "strategy_version": "0",
    }
    base.update(overrides)
    return base


def test_replay_is_reproducible_and_labeled_simulated() -> None:
    book = _book()
    manifest = _manifest()
    first = replay(book, manifest)
    second = replay(book, manifest)
    assert first["execution_enabled"] is False
    assert first["result_kind"] == "simulated_observation"
    assert first["checksum"] == second["checksum"] == manifest_checksum(manifest)
    assert first["ledger"] == second["ledger"]
    assert first["ending_cash_rao"] == second["ending_cash_rao"]
    assert first["yield_mode"] == "not_modeled"
    assert first["headline_excludes_yield"] is True
    assert first["yield_pnl_rao"] == 0
    assert first["network_fee"] == "not_modeled"
    assert first["price_pnl_rao"] == first["ending_cash_rao"] - 100 * RAO
    _reconcile(first, 100 * RAO)


def test_delay_uses_the_fill_block_quote_and_refuses_a_missing_one() -> None:
    book = _book()
    at_zero = replay(book, _manifest(fill_delay_blocks=0, horizon_blocks=1, orders=[{"decision_block": PIN, "lifecycle_id": 10}]))
    at_one = replay(book, _manifest(run_id="d1", fill_delay_blocks=1, horizon_blocks=1, orders=[{"decision_block": PIN, "lifecycle_id": 10}]))
    at_five = replay(book, _manifest(run_id="d5", fill_delay_blocks=5, horizon_blocks=1, orders=[{"decision_block": PIN, "lifecycle_id": 10}]))
    assert _fill(at_zero)["block"] == PIN
    assert _fill(at_one)["block"] == PIN + 1
    assert _fill(at_five)["block"] == PIN + 5
    assert _fill(at_zero)["alpha_rao"] != _fill(at_one)["alpha_rao"] != _fill(at_five)["alpha_rao"]
    missing = replay(
        book,
        _manifest(run_id="gap", fill_delay_blocks=2, orders=[{"decision_block": PIN, "lifecycle_id": 10}]),
    )
    assert missing["ledger"] == []
    assert missing["decisions"][0]["reason"] == "no_quote_at_fill"


def test_later_price_does_not_change_an_earlier_fill() -> None:
    data = build_fixture()
    original = replay(_book(data), _manifest())
    changed = copy.deepcopy(data)
    for row in changed["quotes"]:
        if row["lifecycle_id"] == 11 and row["block_number"] == 8801 and row["direction"] == "tao_to_alpha":
            row["output_rao"] = 1
    later = replay(_book(changed), _manifest())
    assert later["ledger"] == original["ledger"]
    bumped = False
    for row in changed["quotes"]:
        if (
            not bumped
            and row["lifecycle_id"] == 11
            and row["block_number"] == PIN
            and row["direction"] == "tao_to_alpha"
            and row["size_rao"] == RAO
        ):
            row["output_rao"] = row["output_rao"] + 50
            bumped = True
    for row in changed["quotes"]:
        if row["lifecycle_id"] == 11 and row["block_number"] == PIN and row["direction"] == "alpha_to_tao" and row["size_rao"] == RAO:
            row["size_rao"] = RAO + 50
            break
    moved = replay(_book(changed), _manifest())
    assert _fill(moved)["alpha_rao"] == _fill(original)["alpha_rao"] + 50


def test_depth_impact_exit_and_reserve_multiple_are_distinct() -> None:
    book = _book()
    depth = replay(book, _manifest(run_id="depth", orders=[{"decision_block": PIN, "lifecycle_id": 46}]))
    impact = replay(book, _manifest(run_id="impact", orders=[{"decision_block": PIN, "lifecycle_id": 16}]))
    missing_exit = replay(book, _manifest(run_id="exit", orders=[{"decision_block": PIN, "lifecycle_id": 47}]))
    huge = 300_000 * RAO
    reserve = replay(
        book,
        _manifest(
            run_id="reserve",
            orders=[{"decision_block": PIN, "lifecycle_id": 11, "size_rao": huge}],
        ),
    )
    missing_slip = replay(book, _manifest(run_id="slip", orders=[{"decision_block": PIN, "lifecycle_id": 48}]))
    zero_slip = replay(book, _manifest(run_id="zero", orders=[{"decision_block": PIN, "lifecycle_id": 49}]))
    assert depth["decisions"][0]["reason"] == "depth_cap" and depth["ledger"] == []
    assert impact["decisions"][0]["reason"] == "impact_cap" and impact["ledger"] == []
    assert missing_exit["decisions"][0]["reason"] == "missing_exit_quote" and missing_exit["ledger"] == []
    assert reserve["decisions"][0]["reason"] == "reserve_multiple" and reserve["ledger"] == []
    assert missing_slip["decisions"][0]["reason"] == "missing_impact" and missing_slip["ledger"] == []
    assert _fill(zero_slip)["kind"] == "fill"


def test_position_subnet_exposure_and_cash_limits() -> None:
    book = _book()
    orders = [
        {"decision_block": PIN, "lifecycle_id": 11},
        {"decision_block": PIN, "lifecycle_id": 12},
        {"decision_block": PIN, "lifecycle_id": 7},
        {"decision_block": PIN, "lifecycle_id": 6},
    ]
    fourth = replay(book, _manifest(run_id="pos", horizon_blocks=10_000, orders=orders))
    assert "position_limit" in {row["reason"] for row in fourth["decisions"]}
    assert sum(1 for row in fourth["ledger"] if row["kind"] == "fill") == 3
    freed = replay(
        book,
        _manifest(
            run_id="free",
            horizon_blocks=10_000,
            orders=[
                {"decision_block": PIN, "lifecycle_id": 11},
                {"decision_block": PIN, "lifecycle_id": 12},
                {"decision_block": PIN, "lifecycle_id": 7},
                {"action": "SELL", "decision_block": PIN + 1, "lifecycle_id": 11},
                {"decision_block": PIN + 1, "lifecycle_id": 6},
            ],
        ),
    )
    assert any(row["lifecycle_id"] == 6 and row["reason"] == "filled" for row in freed["decisions"])
    subnet = replay(book, _manifest(run_id="sub", max_subnet_share="0.001"))
    exposure = replay(book, _manifest(run_id="exp", max_total_exposure="0.001"))
    cash = replay(book, _manifest(run_id="cash", min_cash_rao=99 * RAO + RAO // 2))
    assert subnet["decisions"][0]["reason"] == "subnet_cap" and subnet["ledger"] == []
    assert exposure["decisions"][0]["reason"] == "exposure_cap" and exposure["ledger"] == []
    assert cash["decisions"][0]["reason"] == "cash_reserve" and cash["ledger"] == []
    refused = replay(book, _manifest(run_id="unset", max_pool_share=None))
    assert refused["status"] == "limits_unset" and refused["ledger"] == []


def test_kill_survives_restart_and_flatten_closes() -> None:
    book = _book()
    lost = replay(
        book,
        _manifest(run_id="kill", kill_drawdown_rao=1, horizon_blocks=5, orders=[{"decision_block": PIN, "lifecycle_id": 11}]),
    )
    assert lost["killed"] is True
    state = ReplayState.from_dict(lost["state"])
    later = replay(
        book,
        _manifest(
            run_id="kill",
            kill_drawdown_rao=1,
            horizon_blocks=5,
            orders=[{"decision_block": PIN, "lifecycle_id": 11}, {"decision_block": 8500, "lifecycle_id": 7}],
        ),
        state,
    )
    assert later["killed"] is True
    assert later["decisions"][-1]["reason"] == "kill_halt"
    assert sum(1 for row in later["ledger"] if row["kind"] == "fill") == 1
    clear_kill(state, at="2026-12-06T16:00:00+00:00", actor="owner")
    assert state.killed is False and state.kill_cleared_at == "2026-12-06T16:00:00+00:00"
    flat = replay(
        book,
        _manifest(
            run_id="flat",
            kill_drawdown_rao=1,
            kill_flatten=True,
            horizon_blocks=10_000,
            orders=[{"decision_block": PIN, "lifecycle_id": 11}],
        ),
    )
    assert flat["killed"] is True
    assert flat["open_positions"] == 0
    assert any(row["kind"] == "flatten" for row in flat["ledger"])


def test_stop_records_slippage_and_deregistration_pays_the_fixture() -> None:
    book = _book()
    stopped = replay(
        book,
        _manifest(
            run_id="stop",
            fill_delay_blocks=1,
            horizon_blocks=2_000,
            orders=[{"decision_block": PIN, "lifecycle_id": 10}],
        ),
    )
    stop = next(row for row in stopped["ledger"] if row["kind"] == "stop")
    assert stop["block"] == 8500 + 1
    assert stop["stop_slippage_rao"] is not None
    assert stop["quote_block"] == 8501
    dissolved = replay(
        book,
        _manifest(
            run_id="end",
            horizon_blocks=20_000,
            orders=[{"decision_block": PIN, "lifecycle_id": 3}],
        ),
    )
    settlement = next(row for row in dissolved["ledger"] if row["kind"] == "DEREGISTRATION_SETTLEMENT")
    assert settlement["cash_delta_rao"] == 2_500_000_000
    assert settlement["fee_rao"] == 0
    assert settlement["price_impact_rao"] == 0
    assert dissolved["open_positions"] == 0
    again = replay(
        book,
        _manifest(
            run_id="end",
            horizon_blocks=20_000,
            orders=[{"decision_block": PIN, "lifecycle_id": 3}, {"action": "SELL", "decision_block": 9100, "lifecycle_id": 3}],
        ),
    )
    assert sum(1 for row in again["ledger"] if row["kind"] == "DEREGISTRATION_SETTLEMENT") == 1


def test_accounting_does_not_charge_impact_twice_and_resume_is_idempotent() -> None:
    book = _book()
    manifest = _manifest(horizon_blocks=5)
    report = replay(book, manifest)
    _reconcile(report, 100 * RAO)
    fill = _fill(report)
    exit_row = next(row for row in report["ledger"] if row["kind"] == "exit")
    assert report["ending_cash_rao"] == 100 * RAO + fill["cash_delta_rao"] + exit_row["cash_delta_rao"]
    assert fill["fee_rao"] > 0 and exit_row["fee_rao"] > 0
    # Fee and slippage stay inside the quote. They are not subtracted again.
    assert report["ending_cash_rao"] != 100 * RAO + fill["cash_delta_rao"] + exit_row["cash_delta_rao"] - fill["fee_rao"]
    partial = replay(book, manifest, stop_after=1)
    assert len(partial["ledger"]) == 1
    resumed = replay(book, manifest, ReplayState.from_dict(partial["state"]))
    full = replay(book, manifest)
    assert resumed["ledger"] == full["ledger"]
    assert resumed["ending_cash_rao"] == full["ending_cash_rao"]


def test_price_moved_refuses_without_a_fill() -> None:
    report = replay(_book(), _manifest(run_id="move", fill_delay_blocks=1, orders=[{"decision_block": PIN, "lifecycle_id": 12}]))
    assert report["decisions"][0]["reason"] == "price_moved"
    assert report["ledger"] == []


def _fill(report: dict) -> dict:
    return next(row for row in report["ledger"] if row["kind"] == "fill")


def _reconcile(report: dict, start: int) -> None:
    cash = start
    for row in report["ledger"]:
        cash += int(row.get("cash_delta_rao") or 0)
    assert cash == report["ending_cash_rao"]
