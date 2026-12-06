"""Emission-yield arm, spot slippage, address tags, and the outside-signal log."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import create_engine, text

from app.analytics.address_labels import AddressLabel, load_labels, tag_transfer
from app.analytics.slippage_crosscheck import adverse_slippage_vs_spot, compare_to_impact
from app.application.outside_signals import (
    emission_yield,
    record_signal,
    score_signal,
    shortlist_uses_source,
    source_passed,
    window_return,
)
from app.backtesting.ranking_edge import RankingConfig, Slot, TrialRegistry, run_ranking
from app.database.research_guard import assert_migration_database
from app.workers.outside_signals import main
from tests.test_ranking_edge import _planted_net, _slots

RAO = 1_000_000_000
ROOT = Path(__file__).resolve().parents[1]


def test_emission_yield_is_an_extra_arm_and_uses_the_window_end() -> None:
    assert emission_yield(None, RAO) is None
    assert emission_yield(2 * RAO, None) is None
    assert emission_yield(2 * RAO, RAO) == "2"
    assert window_return((100, 50, 200)) == Decimal("1")
    assert window_return((100, 50, 200)) != (Decimal(50) - Decimal(100)) / Decimal(100)
    plain = run_ranking(_slots(_planted_net), RankingConfig(), TrialRegistry())
    yielded = run_ranking(_slots_with_yield(), RankingConfig(), TrialRegistry())
    assert plain["decision"] == yielded["decision"] == "PASS"
    assert plain["arms"]["emission_yield_rao"] is None
    assert yielded["arms"]["emission_yield_rao"] < yielded["arms"]["btis_top3_rao"]
    assert "emission-yield" in yielded["trial_ids"]
    assert yielded["addendum_sha256"]
    assert yielded["execution_enabled"] is False


def test_stake_and_unstake_share_the_spot_baseline() -> None:
    spot = RAO
    buy = adverse_slippage_vs_spot(side="stake", execution_price_rao=spot + spot // 20, spot_rao=spot)
    sell = adverse_slippage_vs_spot(side="unstake", execution_price_rao=spot - spot // 20, spot_rao=spot)
    assert buy == Decimal("0.05")
    assert sell == Decimal("0.05")
    one_to_one = (Decimal(spot - spot // 20) - Decimal(RAO)) / Decimal(RAO)
    assert sell != one_to_one
    report = compare_to_impact(
        side="stake",
        execution_price_rao=spot + spot // 20,
        spot_rao=spot,
        tao_slippage_rao=10_000_000,
        size_rao=RAO,
    )
    assert report["baseline"] == "spot"
    assert report["charged_twice"] is False
    assert Decimal(report["slippage_vs_spot"]) != Decimal(report["price_impact"])
    assert report["execution_enabled"] is False


def test_exchange_labels_mark_an_internal_cold_move() -> None:
    labels = {
        "hot": AddressLabel("hot", "binance", "hot"),
        "cold": AddressLabel("cold", "binance", "cold"),
    }
    assert tag_transfer(labels, "hot", "cold") == "internal_cold"
    assert tag_transfer(labels, "hot", "somewhere-else") == "exchange"
    assert tag_transfer(labels, "left", "right") == "unknown"
    loaded = load_labels(ROOT / "config" / "address_labels.yaml")
    assert loaded == {}
    assert tag_transfer(loaded, "hot", "cold") == "unknown"


def test_outside_signals_stay_off_the_shortlist() -> None:
    whale = record_signal(
        source_handle="@WhaleNewsDaily",
        claim="coins left an exchange",
        asset="BTC",
        direction="down",
        horizon_blocks=600,
        as_of=datetime(2026, 12, 6, tzinfo=timezone.utc),
    )
    assert whale.excluded is True
    scored = score_signal(whale, -1)
    assert scored.outcome == "hit"
    hits = tuple("hit" for _ in range(20))
    assert source_passed("@WhaleNewsDaily", hits) is False
    assert shortlist_uses_source("@WhaleNewsDaily", hits) is False
    assert source_passed("@desk", tuple("hit" for _ in range(19))) is False
    assert source_passed("@desk", hits) is True
    assert shortlist_uses_source("@desk", tuple("miss" for _ in range(20))) is False
    text = json.loads(_capture(["record", "--source", "@WhaleNewsDaily", "--claim", "a move", "--asset", "BTC", "--direction", "up", "--horizon-blocks", "600", "--as-of", "2026-12-06T12:00:00Z"]))
    assert text["excluded"] is True
    assert text["shortlist_uses_source"] is False
    assert text["execution_enabled"] is False
    scored_text = json.loads(_capture(["score", "--direction", "up", "--later-return-rao", "5"]))
    assert scored_text["outcome"] == "hit"
    assert scored_text["execution_enabled"] is False


def test_outside_signal_table_rejects_execution_and_the_production_name() -> None:
    try:
        assert_migration_database("btis")
    except RuntimeError as exc:
        assert "btis" in str(exc)
    else:
        raise AssertionError("production name")
    engine = create_engine("postgresql:///btis_research_test")
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS btis.outside_signals"))
        connection.execute(
            text(
                "CREATE TABLE btis.outside_signals ("
                "signal_id BIGSERIAL PRIMARY KEY, "
                "source_handle TEXT NOT NULL, "
                "claim TEXT NOT NULL, "
                "asset TEXT NOT NULL, "
                "direction TEXT NOT NULL, "
                "horizon_blocks INTEGER NOT NULL, "
                "as_of TIMESTAMPTZ NOT NULL, "
                "later_return_rao BIGINT, "
                "outcome TEXT, "
                "excluded BOOLEAN NOT NULL DEFAULT FALSE, "
                "execution_enabled BOOLEAN NOT NULL DEFAULT FALSE, "
                "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
                "CONSTRAINT outside_signal_direction CHECK (direction IN ('up', 'down', 'flat')), "
                "CONSTRAINT outside_signal_horizon CHECK (horizon_blocks > 0), "
                "CONSTRAINT outside_signal_outcome CHECK (outcome IS NULL OR outcome IN ('hit', 'miss')), "
                "CONSTRAINT outside_signal_execution CHECK (execution_enabled = FALSE))"
            )
        )
        nested = connection.begin_nested()
        try:
            connection.execute(
                text(
                    "INSERT INTO btis.outside_signals "
                    "(source_handle, claim, asset, direction, horizon_blocks, as_of, execution_enabled) "
                    "VALUES ('@desk', 'up', 'netuid:1', 'up', 600, now(), TRUE)"
                )
            )
        except Exception as exc:
            nested.rollback()
            assert "execution" in str(exc).lower()
        else:
            raise AssertionError("execution row")
        connection.execute(text("DROP TABLE btis.outside_signals"))
    engine.dispose()


def _slots_with_yield() -> tuple[Slot, ...]:
    rows = []
    for slot in _slots(_planted_net):
        yield_map = {name: str(Decimal(1) / Decimal(name)) for name in slot.eligible}
        rows.append(Slot(**{**slot.__dict__, "emission_yield": yield_map}))
    return tuple(rows)


def _capture(argv: list[str]) -> str:
    import io
    from contextlib import redirect_stdout

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        assert main(argv) == 0
    return buffer.getvalue()
