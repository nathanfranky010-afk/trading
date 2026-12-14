"""Percentage sizing through the real paper worker, journal, quotes, and replay.

Each test owns fresh, uniquely named schemas on a guarded PostgreSQL test DB.
This allows independent committed sessions for restart and concurrency without
modifying pre-existing tables or invoking Alembic.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION, RuntimeQuote
from app.api.app import create_app
from app.backtesting.execution.runtime_quote import QuoteRequest
from app.config.loader import load_config
from app.core.errors import ConfigError
from app.database.models import Base, LiquidityEstimate, SubnetPoolSnapshot
from app.database.models.btps import BtpsBase, PaperAccount, PaperEntry, PaperFill, PaperOrder, PaperReservation, PaperSnapshot, PaperWorker
from app.database.models.btrs import BtrsBase, RiskDecision, RiskPolicy
from app.database.models.btss import BtssBase, StrategySignal
from app.paper.account import deposit, post_buy, snapshot, withdraw
from app.paper.capital import assess_purchase
from app.paper.database import paper_transaction, serialization_failure
from app.paper.policy import stored_policy
from app.paper.replay import resume_replay, step
from app.paper.settings import apply_settings_form
from app.paper.signal import propose
from app.paper.worker import run_once
from app.strategy.validation import approve_strategy, validate_signal
from app.workers.backtest import _store
from app.workers.paper import _quote_plan
from tests.isolation import isolated_schemas
from tests.test_paper_capital import TAO, form
from tests.test_paper_exit_gates import _checkpoint, _signal, _version
from tests.test_paper_recheck import WHEN, _block, _lifecycles, _market

pytestmark = pytest.mark.usefixtures("paper_fixture_clock")


BLOCK = 1000


@contextmanager
def _test_store():
    url = os.environ.get("BTIS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    metadata = [Base.metadata, BtssBase.metadata, BtrsBase.metadata, BtpsBase.metadata]
    with isolated_schemas(url, metadata) as (isolated, schemas):
        with isolated.begin() as conn:
            parent = schemas["btis"] + ".subnet_pool_snapshots"
            conn.exec_driver_sql(f"CREATE TABLE {parent}_fixture PARTITION OF {parent} DEFAULT")
        yield isolated


@pytest.fixture
def engine():
    with _test_store() as isolated:
        yield isolated


def _seed(session, ids=("capital-buy",)):
    for number in range(BLOCK - 2, BLOCK + 1):
        _block(session, number)
    session.flush()
    target, peer = _lifecycles(session, BLOCK)
    _market(session, target, peer, BLOCK)
    _checkpoint(session, BLOCK)
    version = _version(session, "capital-strategy", WHEN)
    approve_strategy(session, version.id, "operator", "capital fixture", WHEN)
    for name in ids:
        _signal(session, version, target.id, name, "BUY", WHEN, BLOCK, TAO)
        validate_signal(session, name, "operator", WHEN + timedelta(hours=1), WHEN)
    return target, peer


def _account(session, **options):
    fields = form(arm="on", policy_form="1", require_expiry="on", max_spot_age_blocks="5", **options)
    return apply_settings_form(session, fields, [1], WHEN).account_id


def _quote(session, lifecycle, size, output, *, direction="tao_to_alpha", block=BLOCK, slippage=0):
    request = QuoteRequest(lifecycle.id, lifecycle.netuid, block, direction, size)
    _store(session, {request: RuntimeQuote(output, 1, slippage)}, WHEN)


def test_worker_quotes_fractional_target_and_restarts_without_reposting(engine):
    settings = load_config(require_database=False)
    with Session(engine) as setup, setup.begin():
        target, _ = _seed(setup)
        account = _account(setup)
        expected = QuoteRequest(target.id, target.netuid, BLOCK, "tao_to_alpha", 1_200_000_000)
        assert _quote_plan(setup, setup.get(PaperAccount, account), settings) == [expected]
        _quote(setup, target, expected.size_rao, 2*TAO, slippage=19)
        assert _quote_plan(setup, setup.get(PaperAccount, account), settings) == []
    with Session(engine) as worker, worker.begin():
        assert run_once(worker, account).processed == 1
    with Session(engine) as restarted, restarted.begin():
        order = restarted.scalars(select(PaperOrder)).one()
        decision = restarted.scalars(select(RiskDecision)).one()
        policy = stored_policy(restarted.get(PaperWorker, account))
        stored = restarted.get(RiskPolicy, decision.policy_id)
        assert stored.capital_policy == policy.capital_document()
        assert stored.version == order.policy_version == policy.version
        assert order.status == "filled" and order.requested_rao == order.permitted_rao == expected.size_rao
        assert decision.capital_inputs["protected_floor_rao"] == 12*TAO
        assert decision.capital_inputs["cash_after_rao"] == 120*TAO - expected.size_rao
        assert decision.capital_inputs["quote"]["model"] == MODEL_VERSION
        fill = restarted.scalars(select(PaperFill)).one()
        assert (fill.size_rao, fill.output_rao, fill.fee_rao) == (expected.size_rao, 2*TAO, 1)
        assert snapshot(restarted, account).available_rao == 120*TAO - expected.size_rao
        assert not fill.execution_enabled and not decision.execution_enabled
        assert run_once(restarted, account).processed == 0
        for changed in (policy, replace(policy, risk_budget=Decimal("0.04")), replace(policy, capital=None, version="legacy-fixed")):
            retry = propose(restarted, changed, account, order.signal_id, WHEN, TAO, ignore_cursor_stale=True)
            assert retry.decision.decision_id == decision.decision_id
        assert restarted.scalar(select(func.count()).select_from(PaperFill)) == 1
        assert restarted.scalar(select(func.count()).select_from(PaperEntry).where(PaperEntry.kind == "buy")) == 1


def test_distinct_concurrent_buys_cannot_spend_the_same_cash_or_reservation(engine):
    _competing_buys(engine, settle=True)


@pytest.mark.parametrize("isolation", ["REPEATABLE READ", "SERIALIZABLE"])
@pytest.mark.parametrize("settle", [True, False], ids=["fill", "open-reservation"])
def test_concurrent_buys_with_a_pinned_transaction_snapshot(engine, isolation, settle, monkeypatch):
    if not settle:
        monkeypatch.setattr("app.paper.signal._fill", lambda *_: None)
    _competing_buys(engine.execution_options(isolation_level=isolation), settle=settle)


def _competing_buys(engine, *, settle):
    with Session(engine) as setup, setup.begin():
        target, _ = _seed(setup, ("pending", "concurrent-a", "concurrent-b"))
        account = _account(setup, purchase_fraction="0.5")
        setup.add(PaperReservation(
            account_id=account, signal_id="pending", decision_id="pending", permitted_rao=30*TAO,
            policy_version="legacy", expires_at=WHEN + timedelta(hours=1),
        ))
        _quote(setup, target, 60*TAO, 60*TAO)
    start = Barrier(2)

    def buy(name):
        attempts = 0

        def attempt(session):
            nonlocal attempts
            attempts += 1
            policy = stored_policy(session.get(PaperWorker, account))
            if attempts == 1:
                start.wait(timeout=10)  # Both transactions have already established their snapshots.
            return propose(session, policy, account, name, WHEN, TAO).reason

        return paper_transaction(engine, attempt), attempts

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(buy, ("concurrent-a", "concurrent-b")))
    expected = "approved" if settle else "no_quote"
    assert sorted(reason for reason, tries in results) == [expected, "protected_reserve"]
    if engine.get_execution_options().get("isolation_level") in {"REPEATABLE READ", "SERIALIZABLE"}:
        assert sorted(tries for reason, tries in results) == [1, 2]
    with Session(engine) as restarted:
        book = snapshot(restarted, account)
        cash, reserved = (60*TAO, 30*TAO) if settle else (120*TAO, 90*TAO)
        assert (book.tao_rao, book.reserved_rao, book.available_rao) == (cash, reserved, 30*TAO)
        assert restarted.scalar(select(func.count()).select_from(PaperFill)) == int(settle)
        assert restarted.scalar(select(func.count()).select_from(PaperOrder)) == 2
        rejected = restarted.scalars(select(RiskDecision).where(RiskDecision.verdict == "REJECT")).one()
        assert rejected.capital_inputs["reserved_rao"] == reserved
        assert rejected.capital_inputs["available_rao"] == 30*TAO


def test_direct_caller_must_retry_after_a_concurrent_journal_withdrawal(engine):
    with Session(engine) as setup, setup.begin():
        target, _ = _seed(setup)
        account = _account(setup, purchase_fraction="0.5")
        _quote(setup, target, 60*TAO, TAO)
    pinned = engine.execution_options(isolation_level="REPEATABLE READ")
    with pytest.raises(DBAPIError) as conflict:
        with Session(pinned) as first, first.begin():
            policy = stored_policy(first.get(PaperWorker, account))
            assert snapshot(first, account).available_rao == 120*TAO
            with Session(engine) as second, second.begin():
                withdraw(second, account, "funding-change", 108*TAO)
            propose(first, policy, account, "capital-buy", WHEN, TAO)
    assert serialization_failure(conflict.value)
    with Session(engine) as check, check.begin():
        assert check.scalar(select(func.count()).select_from(PaperOrder)) == 0
        assert check.scalar(select(func.count()).select_from(PaperReservation)) == 0
        assert check.scalar(select(func.count()).select_from(PaperFill)) == 0
        rerun = propose(check, stored_policy(check.get(PaperWorker, account)), account, "capital-buy", WHEN, TAO)
        assert rerun.reason == "protected_reserve" and snapshot(check, account).available_rao == 12*TAO


def test_paper_journal_rejects_fractional_inputs_before_numeric_columns_round_them(engine):
    with Session(engine) as session, session.begin():
        target, _ = _seed(session)
        account = _account(session)
        with pytest.raises(ConfigError, match="whole rao"):
            deposit(session, account, "bad-deposit", Decimal("1.5"))
        with pytest.raises(ConfigError, match="whole rao"):
            post_buy(session, account, "bad-receipt", target.id, 1, Decimal("NaN"))
        result = deposit(session, account, "corrected-deposit", Decimal("1.00"))
        assert result.available_rao == 120*TAO + 1 and not result.alpha_rao
        assert session.scalars(select(PaperEntry.ref).order_by(PaperEntry.id)).all() == ["opening", "corrected-deposit"]


def test_switch_to_percentage_does_not_settle_an_old_unquoted_fixed_order(engine, monkeypatch):
    with Session(engine) as session, session.begin():
        target, _ = _seed(session)
        account = _account(session, sizing_mode="fixed")
        fixed = stored_policy(session.get(PaperWorker, account))
        assert fixed.capital is None and not fixed.require_quote
        original = propose(session, fixed, account, "capital-buy", WHEN, TAO)
        assert original.reason == "no_quote" and original.reserved_rao == TAO
        _account(session, reserve_fraction="0.999")
        _quote(session, target, TAO, 2*TAO)
    with Session(engine) as restarted, restarted.begin():
        policy = stored_policy(restarted.get(PaperWorker, account))
        retry = propose(restarted, policy, account, "capital-buy", WHEN, TAO)
        assert retry.reason == "no_quote" and retry.reserved_rao == TAO
        assert retry.decision.decision_id == original.decision.decision_id
        book = snapshot(restarted, account)
        assert (book.tao_rao, book.reserved_rao, book.alpha_rao) == (120*TAO, TAO, {})
        assert restarted.scalar(select(func.count()).select_from(PaperOrder)) == 1
        assert restarted.scalar(select(func.count()).select_from(PaperFill)) == 0
        monkeypatch.setattr("app.paper.pricing.utc_now", lambda: WHEN + timedelta(days=1))
        expired = propose(restarted, policy, account, "capital-buy", WHEN, TAO)
        assert expired.reason == "stale" and expired.reserved_rao == 0
        assert snapshot(restarted, account).available_rao == 120*TAO


def test_fixed_and_percentage_accounts_fill_independent_sizes_for_the_same_signal(engine):
    with Session(engine) as session, session.begin():
        target, _ = _seed(session)
        target_id = target.id
        fixed = _account(session, sizing_mode="fixed", name="fixed", run_id="fixed-run")
        percentage = _account(session)
        _quote(session, target, TAO, 2*TAO)
        _quote(session, target, 1_200_000_000, 2_300_000_000)
    for account in (fixed, percentage):
        with Session(engine) as worker, worker.begin():
            assert run_once(worker, account).processed == 1
    with Session(engine) as restarted:
        rows = {r.paper_account_id: r for r in restarted.scalars(select(RiskDecision))}
        assert rows[fixed].decision_id != rows[percentage].decision_id
        assert rows[fixed].permitted_rao == TAO and rows[fixed].capital_inputs is None
        assert rows[percentage].permitted_rao == 1_200_000_000
        assert snapshot(restarted, fixed).alpha_rao == {target_id: 2*TAO}
        assert snapshot(restarted, percentage).alpha_rao == {target_id: 2_300_000_000}


def test_net_liquidation_uses_full_held_size_at_the_pin_and_its_own_drawdown_history(engine):
    with Session(engine) as session, session.begin():
        target, peer = _seed(session, ("capital-buy", "missing-mark"))
        account = _account(session, valuation="net_liquidation", max_drawdown_fraction="0.10")
        post_buy(session, account, "prior-position", peer.id, 20*TAO, 80*TAO)
        worker = session.get(PaperWorker, account)
        policy = stored_policy(worker)
        signal = session.get(StrategySignal, "capital-buy")
        for size, block in ((79*TAO, BLOCK), (80*TAO, BLOCK+1)):
            _quote(session, peer, size, 30*TAO, direction="alpha_to_tao", block=block)
        _quote(session, peer, 80*TAO, 900*TAO, direction="alpha_to_tao")
        exact = session.get(LiquidityEstimate, (peer.id, BLOCK, "alpha_to_tao", 80*TAO, MODEL_VERSION))
        exact.stale = True
        plan, missing = assess_purchase(session, account, signal, policy)
        assert plan.reason == "missing_equity" and plan.inputs["equity_rao"] is None
        assert missing == [QuoteRequest(peer.id, peer.netuid, BLOCK, "alpha_to_tao", 80*TAO)]
        rejected = propose(session, policy, account, "missing-mark", WHEN, TAO)
        assert rejected.reason == "missing_equity" and rejected.reserved_rao == 0
        # Even a non-stale quote cannot liquidate an asset after this generation ended.
        exact.stale = False
        peer.ended_block = BLOCK
        inactive, needed = assess_purchase(session, account, signal, policy)
        assert inactive.reason == "missing_equity" and not needed
        assert inactive.inputs["marks"][str(peer.id)]["reason"] == "inactive_lifecycle"
        spot_policy = replace(policy, capital=replace(policy.capital, valuation="spot"))
        unpriced, _ = assess_purchase(session, account, signal, spot_policy)
        assert unpriced.inputs["marks"][str(peer.id)]["reason"] == "inactive_lifecycle"
        peer.ended_block = None
        target.ended_block = BLOCK
        unusable, needed = assess_purchase(session, account, signal, policy)
        assert unusable.reason == "inactive_lifecycle" and not needed
        target.ended_block = None
        # An old spot peak cannot veto an NLV decision. A later NLV peak cannot either.
        for method, block in (("spot", BLOCK), ("net_liquidation", BLOCK+1)):
            session.add(PaperSnapshot(account_id=account, block_number=block, as_of=WHEN,
                                      equity_tao_rao=300*TAO, cash_tao_rao=100*TAO, reserved_rao=0,
                                      realized_tao_rao=0, holdings_rao={}, valuation_method=method))
        _quote(session, peer, 80*TAO, 18*TAO, direction="alpha_to_tao")
        plan, missing = assess_purchase(session, account, signal, policy)
        assert plan.inputs["equity_rao"] == 118*TAO and plan.inputs["peak_rao"] == 120*TAO
        assert missing == [QuoteRequest(target.id, target.netuid, BLOCK, "tao_to_alpha", 1_180_000_000)]
        _quote(session, target, 1_180_000_000, TAO)
        result = propose(session, policy, account, signal.signal_id, WHEN, TAO)
        assert result.decision.permitted_rao == 1_180_000_000
        latest = session.scalars(select(PaperSnapshot).order_by(PaperSnapshot.id.desc())).first()
        assert latest.valuation_method == "net_liquidation"
        assert latest.equity_before_tao_rao == 118*TAO
        assert latest.equity_tao_rao is None  # no full liquidation quote for the newly acquired alpha


def test_position_and_target_use_the_actual_spot_observation_not_the_signal_reference(engine):
    with Session(engine) as session, session.begin():
        target, _ = _seed(session)
        target.first_seen_block = target.registered_at_block = BLOCK - 2
        account = _account(session)
        signal = session.get(StrategySignal, "capital-buy")
        policy = replace(stored_policy(session.get(PaperWorker, account)), max_spot_age_blocks=0)
        session.get(SubnetPoolSnapshot, (BLOCK-2, target.id)).spot_price_rao = TAO
        signal.reference_price_rao = TAO  # The old signal reference would imply equity of 180 TAO.
        session.get(SubnetPoolSnapshot, (BLOCK, target.id)).spot_price_rao = TAO // 10
        post_buy(session, account, "held", target.id, 20*TAO, 80*TAO)
        _quote(session, target, 1_800_000_000, 2*TAO)
        _quote(session, target, 1_080_000_000, 2*TAO)
        result = propose(session, policy, account, signal.signal_id, WHEN, TAO)
        assert result.reason == "approved" and result.decision.permitted_rao == 1_080_000_000
        evidence = result.decision.capital_inputs
        assert evidence["equity_rao"] == 108*TAO
        assert evidence["target_spot"] == {"block": BLOCK, "spot_rao": TAO // 10}
        assert evidence["marks"][str(target.id)]["block"] == BLOCK
        saved = session.scalars(select(PaperSnapshot)).one()
        assert saved.equity_before_tao_rao == 108*TAO
        assert saved.equity_tao_rao == 100*TAO - 1_080_000_000 + 82*TAO // 10


def test_held_peer_spot_obeys_age_lifecycle_and_future_boundaries(engine):
    with Session(engine) as session, session.begin():
        _, peer = _seed(session)
        account = _account(session)
        signal = session.get(StrategySignal, "capital-buy")
        policy = stored_policy(session.get(PaperWorker, account))
        post_buy(session, account, "peer", peer.id, 20*TAO, 80*TAO)
        _block(session, BLOCK + 1)
        session.flush()
        for height in (BLOCK - 1, BLOCK + 1):
            session.add(SubnetPoolSnapshot(lifecycle_id=peer.id, block_number=height, spot_price_rao=TAO // 10))
        plan, _ = assess_purchase(session, account, signal, policy)
        assert plan.reason == "missing_equity"  # Before registration and after the signal are both unusable.
        peer.first_seen_block = peer.registered_at_block = BLOCK - 1
        strict = replace(policy, max_spot_age_blocks=0)
        plan, _ = assess_purchase(session, account, signal, strict)
        assert plan.reason == "missing_equity" and plan.inputs["marks"][str(peer.id)]["block"] is None
        plan, _ = assess_purchase(session, account, signal, replace(policy, max_spot_age_blocks=1))
        assert plan.inputs["equity_rao"] == 108*TAO and plan.inputs["marks"][str(peer.id)]["block"] == BLOCK - 1
        session.add(SubnetPoolSnapshot(lifecycle_id=peer.id, block_number=BLOCK, spot_price_rao=Decimal("NaN")))
        result = propose(session, policy, account, signal.signal_id, WHEN, TAO)
        assert result.reason == "missing_equity" and result.reserved_rao == 0
        assert result.decision.capital_inputs["marks"][str(peer.id)]["reason"] == "invalid_spot"
        assert session.scalars(select(PaperSnapshot)).one().equity_tao_rao is None


def test_fixed_buy_keeps_its_size_but_cannot_invent_a_spot_block_from_a_signal(engine):
    with Session(engine) as session, session.begin():
        target, _ = _seed(session, ("missing-observation", "observed"))
        account = _account(session, sizing_mode="fixed")
        policy = replace(stored_policy(session.get(PaperWorker, account)), max_spot_age_blocks=0)
        _quote(session, target, TAO, 2*TAO)
        pool = session.get(SubnetPoolSnapshot, (BLOCK, target.id))
        pool.spot_price_rao = None
        rejected = propose(session, policy, account, "missing-observation", WHEN, TAO)
        assert rejected.reason == "missing_mark" and rejected.reserved_rao == 0
        pool.spot_price_rao = TAO // 10
        approved = propose(session, policy, account, "observed", WHEN, TAO)
        assert approved.reason == "approved" and approved.decision.permitted_rao == TAO
        assert session.scalar(select(func.count()).select_from(PaperFill)) == 1


def test_corrupt_liquidation_quote_is_unknown_not_cash_only_or_zero(engine):
    with Session(engine) as session, session.begin():
        _, peer = _seed(session)
        account = _account(session, valuation="net_liquidation")
        signal = session.get(StrategySignal, "capital-buy")
        policy = stored_policy(session.get(PaperWorker, account))
        post_buy(session, account, "peer", peer.id, 20*TAO, 80*TAO)
        _quote(session, peer, 80*TAO, 18*TAO, direction="alpha_to_tao")
        row = session.get(LiquidityEstimate, (peer.id, BLOCK, "alpha_to_tao", 80*TAO, MODEL_VERSION))
        request = QuoteRequest(peer.id, peer.netuid, BLOCK, "alpha_to_tao", 80*TAO)
        for field in ("output_rao", "fee_rao", "slippage_rao", "price_impact"):
            original = getattr(row, field)
            setattr(row, field, Decimal("NaN"))
            session.flush()
            plan, needed = assess_purchase(session, account, signal, policy)
            assert (plan.reason, plan.inputs["equity_rao"], needed) == ("missing_equity", None, [request])
            assert plan.inputs["marks"][str(peer.id)]["quote"][field] is None
            setattr(row, field, original)
        row.output_rao = 0  # An observed zero is a real mark. Fees are already in the output.
        plan, _ = assess_purchase(session, account, signal, policy)
        assert plan.inputs["equity_rao"] == 100*TAO


def test_corrupt_high_water_mark_cannot_silently_relax_the_drawdown_limit(engine):
    with Session(engine) as session, session.begin():
        _seed(session)
        account = _account(session)
        session.add(PaperSnapshot(account_id=account, block_number=BLOCK, as_of=WHEN, valuation_method="spot",
                                  equity_tao_rao=Decimal("NaN"), cash_tao_rao=120*TAO, reserved_rao=0,
                                  realized_tao_rao=0, holdings_rao={}))
        policy = stored_policy(session.get(PaperWorker, account))
        result = propose(session, policy, account, "capital-buy", WHEN, TAO)
        assert result.reason == "missing_mark" and result.decision.capital_inputs["peak_rao"] is None
        assert result.reserved_rao == 0 and snapshot(session, account).available_rao == 120*TAO


def test_corrupt_entry_quotes_cannot_fill_or_hide_a_valid_smaller_quote(engine):
    with Session(engine) as session, session.begin():
        target, _ = _seed(session)
        account = _account(session)
        signal = session.get(StrategySignal, "capital-buy")
        policy = stored_policy(session.get(PaperWorker, account))
        size = 1_200_000_000
        _quote(session, target, size, TAO)
        row = session.get(LiquidityEstimate, (target.id, BLOCK, "tao_to_alpha", size, MODEL_VERSION))
        for field in ("output_rao", "fee_rao", "slippage_rao", "price_impact"):
            original = getattr(row, field)
            setattr(row, field, Decimal("NaN"))
            plan, _ = assess_purchase(session, account, signal, policy)
            assert plan.reason == "invalid_quote" and plan.size_rao is None
            assert plan.inputs["ceiling_quote"][field] is None
            setattr(row, field, original)
        _quote(session, target, size, TAO, slippage=size//2)
        _quote(session, target, 900_000_000, TAO)
        _quote(session, target, 800_000_000, 700_000_000)
        session.get(LiquidityEstimate, (target.id, BLOCK, "tao_to_alpha", 900_000_000, MODEL_VERSION)).fee_rao = Decimal("NaN")
        result = propose(session, policy, account, signal.signal_id, WHEN, TAO)
        assert result.reason == "impact_cap" and result.decision.permitted_rao == 800_000_000
        assert session.scalars(select(PaperFill.output_rao)).one() == 700_000_000


def test_replay_pins_policy_and_reduces_only_to_a_real_impact_qualified_quote(engine):
    with Session(engine) as setup, setup.begin():
        target, _ = _seed(setup)
        account = _account(setup, mode="HISTORICAL_REPLAY", range_start=str(BLOCK), range_end=str(BLOCK))
        policy = stored_policy(setup.get(PaperWorker, account))
        signal = setup.get(StrategySignal, "capital-buy")
        setup.add(LiquidityEstimate(lifecycle_id=target.id, block_number=BLOCK, direction="tao_to_alpha",
                                    size_rao=1_200_000_000, model_version="different-model", output_rao=10*TAO,
                                    fee_rao=0, slippage_rao=0, price_impact=0, stale=False))
        plan, needed = assess_purchase(setup, account, signal, policy)
        assert plan.reason == "no_quote" and needed[0].size_rao == 1_200_000_000
        _quote(setup, target, 1_200_000_000, TAO)
        quote = setup.get(LiquidityEstimate, (target.id, BLOCK, "tao_to_alpha", 1_200_000_000, MODEL_VERSION))
        quote.price_impact = Decimal("-0.1")
        plan, needed = assess_purchase(setup, account, signal, policy)
        assert plan.reason == "invalid_quote" and not needed
        _quote(setup, target, 1_200_000_000, TAO, slippage=60_000_000)
        _quote(setup, target, 750_000_000, 700_000_000, slippage=7_500_000)
        resume_replay(setup, "capital-run", WHEN)
    with Session(engine) as replay, replay.begin():
        assert step(replay, "capital-run", WHEN).processed == 1
    with Session(engine) as restarted, restarted.begin():
        assert step(restarted, "capital-run", WHEN).processed == 0
        item = restarted.scalars(select(RiskDecision)).one()
        assert item.paper_account_id == account
        assert (item.verdict, item.reason, item.requested_rao, item.permitted_rao) == ("REDUCE", "impact_cap", 1_200_000_000, 750_000_000)
        assert item.capital_inputs["quote"]["size_rao"] == 750_000_000
        assert snapshot(restarted, account).available_rao == 120*TAO - 750_000_000
        with pytest.raises(ConfigError, match="new replay run"):
            _account(restarted, mode="HISTORICAL_REPLAY", range_start=str(BLOCK), range_end=str(BLOCK), purchase_fraction="0.02")
        assert stored_policy(restarted.get(PaperWorker, account)).version == item.capital_inputs["policy_version"]
        assert restarted.scalar(select(func.count()).select_from(RiskPolicy)) == 1


def test_independent_risk_approval_is_atomic_and_preserves_unused_versions(engine):
    with Session(engine) as session, session.begin():
        _seed(session)
        with pytest.raises(ConfigError, match="approve the independent risk"):
            _account(session, approve_capital_risk="")
        assert session.scalar(select(func.count()).select_from(PaperAccount)) == 0
        assert session.scalar(select(func.count()).select_from(PaperEntry)) == 0
        account = _account(session, risk_budget="", stop_distance="", approve_capital_risk="")
        pending = stored_policy(session.get(PaperWorker, account))
        result = propose(session, pending, account, "capital-buy", WHEN, TAO)
        assert result.reason == "risk_budget_not_configured" and result.reserved_rao == 0
        with pytest.raises(ConfigError, match="approve the independent risk"):
            _account(session, approve_capital_risk="")
        _account(session)
        approved = stored_policy(session.get(PaperWorker, account))
        _account(session, purchase_fraction="0.02", approve_capital_risk="")
        changed = stored_policy(session.get(PaperWorker, account))
        with pytest.raises(ConfigError, match="approve the independent risk"):
            _account(session, risk_budget="0.01", approve_capital_risk="")
        legacy_form = form()
        del legacy_form["sizing_mode"]
        with pytest.raises(ConfigError, match="choose a sizing mode"):
            apply_settings_form(session, legacy_form, [1], WHEN)
    with Session(engine) as restarted:
        assert stored_policy(restarted.get(PaperWorker, account)).version == changed.version
        assert set(restarted.scalars(select(RiskPolicy.version))) == {pending.version, approved.version, changed.version}
        assert restarted.scalar(select(func.count()).select_from(PaperEntry)) == 1


def test_earlier_decision_does_not_mark_future_holdings_as_historical(engine, monkeypatch):
    with Session(engine) as session, session.begin():
        target, _ = _seed(session, ("later-fill", "earlier-decision"))
        account = _account(session)
        policy = stored_policy(session.get(PaperWorker, account))
        _quote(session, target, 1_200_000_000, TAO)
        monkeypatch.setattr("app.paper.pricing.utc_now", lambda: WHEN + timedelta(seconds=2))
        first = propose(session, policy, account, "later-fill", WHEN + timedelta(seconds=2), TAO)
        assert first.reason == "approved"
        monkeypatch.setattr("app.paper.pricing.utc_now", lambda: WHEN)
        earlier = propose(session, policy, account, "earlier-decision", WHEN, TAO)
        assert earlier.reason == "account_ahead_of_signal"
        assert session.scalar(select(func.count()).select_from(PaperOrder)) == 2
        assert session.scalar(select(func.count()).select_from(PaperSnapshot)) == 1
        assert session.scalar(select(func.count()).select_from(PaperFill)) == 1


def test_earlier_buy_cannot_use_an_account_with_a_later_cash_reservation(engine):
    with Session(engine) as session, session.begin():
        _seed(session, ("pending", "earlier"))
        account = _account(session)
        later = session.get(StrategySignal, "pending")
        later.as_of_block = BLOCK + 1
        session.add(PaperReservation(account_id=account, signal_id=later.signal_id, decision_id="pending",
                                     permitted_rao=TAO, policy_version="fixed", expires_at=WHEN + timedelta(hours=1)))
        policy = stored_policy(session.get(PaperWorker, account))
        result = propose(session, policy, account, "earlier", WHEN, TAO)
        assert result.reason == "account_ahead_of_signal" and result.reserved_rao == 0
        assert session.scalar(select(func.count()).select_from(PaperSnapshot)) == 0
        assert snapshot(session, account).reserved_rao == TAO


def test_settings_http_save_and_readback_use_the_selected_store(engine):
    def wrong_store():
        pytest.fail("Paper settings used the default data store")

    with _test_store() as paper_engine:
        app = create_app(wrong_store, auth=None, research_factory=lambda: Session(engine),
                         paper_factory=lambda: Session(paper_engine))
        with TestClient(app) as client:
            for mode, store, allocation in (("HISTORICAL_REPLAY", "research", "0.01"),
                                            ("REALTIME_PAPER", "paper", "0.04")):
                saved = client.post("/paper/settings", data=form(name=store, mode=mode, purchase_fraction=allocation),
                                    follow_redirects=False)
                assert saved.status_code == 303
                location = saved.headers["location"]
                assert location == f"/btps?account=1&store={store}"
                page = client.get(location)
                assert page.status_code == 200
                assert f'name="purchase_fraction" inputmode="decimal" value="{allocation}"' in page.text
                assert 'value="percentage" selected' in page.text
                assert 'paper-capital-v1:' in page.text
        for database, name in ((engine, "research"), (paper_engine, "paper")):
            with Session(database) as restarted:
                assert restarted.scalars(select(PaperAccount.name)).all() == [name]
                row = restarted.scalars(select(PaperWorker)).one()
                assert row.status == "paused" and row.execution_enabled is False


def test_an_account_without_a_capital_policy_shows_the_limits_in_force(engine):
    from app.api.btps_page import _capital_fields, _stored_fields

    with Session(engine) as session, session.begin():
        _seed(session)
        account = _account(session, sizing_mode="fixed")
        fields = _stored_fields(session, account)
        page = _capital_fields(fields)
    assert fields["sizing_mode"] == "percentage"
    assert fields["purchase_fraction"] == "0.02"
    assert fields["reserve_fraction"] == "0.5"
    assert Decimal(fields["risk_budget"]) == Decimal("0.05")
    assert 'value="percentage" selected' in page
    assert 'value="0.02"' in page
    assert "Fixed TAO" in page and 'value="fixed" selected' not in page
