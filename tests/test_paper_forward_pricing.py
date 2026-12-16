"""Causal paper fills through the real planner, risk service, journal and worker on isolated PostgreSQL."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.liquidity import MODEL_VERSION, RuntimeQuote
from app.backtesting.execution.runtime_quote import QuoteRequest
from app.config.loader import load_config
from app.database.models import Block, LiquidityEstimate, SubnetPoolSnapshot
from app.database.models.btps import PaperAccount, PaperAttempt, PaperFill, PaperOrder, PaperSnapshot, PaperWorker
from app.database.models.btrs import RiskDecision
from app.database.models.btss import SignalHistory, StrategyRun, StrategyVersion
from app.paper import pricing
from app.paper import signal as order_service
from app.paper.account import snapshot
from app.paper.clock_report import clock_report
from app.paper.policy import stored_policy
from app.paper.worker import run_once
from app.strategy.validation import validate_signal
from app.workers.backtest import _store
from app.workers.paper import _quote_plan
from tests.test_paper_capital_postgres import BLOCK, TAO, WHEN, _account, _seed, _test_store
from tests.test_paper_exit_gates import _checkpoint, _signal


def at(seconds):
    return WHEN + timedelta(seconds=seconds)


@pytest.fixture
def market(monkeypatch):
    pricing.clear_execution_waits()
    now = [at(37)]
    monkeypatch.setattr(pricing, "utc_now", lambda: now[0])
    monkeypatch.setenv("BTIS_PAPER_MIN_HOLD_BLOCKS", "0")
    with _test_store() as engine, Session(engine) as session:
        target, _ = _seed(session, ids=())
        account_id = _account(session)
        version = session.scalar(select(StrategyVersion))
        session.scalar(select(StrategyRun)).evaluated_at = at(15)
        signal = _signal(session, version, target.id, "forward-buy", "BUY", WHEN, BLOCK, TAO)
        validate_signal(session, signal.signal_id, "operator", at(1800), at(25))
        parent = session.get(Block, BLOCK)
        for step in range(1, 7):
            header = Block(block_number=BLOCK + step, block_hash=f"forward-{step}",
                           parent_hash=parent.block_hash, block_time=at(step * 12), spec_version=493, source="live")
            session.add(header)
            session.add(SubnetPoolSnapshot(block_number=header.block_number, lifecycle_id=target.id,
                                           tao_reserve_rao=1000*TAO, alpha_reserve_rao=1000*TAO,
                                           spot_price_rao=TAO))
            parent = header
        session.commit()
        yield session, session.get(PaperAccount, account_id), target, signal, now


def request(life, offset, size=1_200_000_000, direction="tao_to_alpha"):
    return QuoteRequest(life.id, life.netuid, BLOCK + offset, direction, size)


def receipt(session, item, output, captured, fee=7):
    _store(session, {item: RuntimeQuote(output, fee, 0)}, captured)


def test_planner_risk_and_fill_use_the_same_first_post_validation_block(market):
    session, account, life, signal, now = market
    config = load_config(require_database=False)
    expected = request(life, 3)
    # Price at observation, post-publication/pre-validation price, and a better later price.
    for offset in (0, 2, 4):
        receipt(session, request(life, offset), 99*TAO, at(12*offset + 1))
    receipt(session, request(life, 3, size=TAO), 150*TAO, at(37))
    now[0] = at(26)
    assert not _quote_plan(session, account, config)
    assert run_once(session, account.id).processed == 0
    assert snapshot(session, account.id).reserved_rao == 0
    now[0] = at(37)
    assert _quote_plan(session, account, config) == [expected]
    assert run_once(session, account.id).processed == 0
    assert session.scalar(select(func.count()).select_from(RiskDecision)) == 0
    receipt(session, expected, 2*TAO, now[0])
    assert run_once(session, account.id).processed == 1
    session.commit()
    assert run_once(session, account.id).processed == 0
    fill = session.scalars(select(PaperFill)).one()
    decision = session.scalars(select(RiskDecision)).one()
    mark = session.scalars(select(PaperSnapshot)).one()
    assert signal.as_of_block == BLOCK
    assert fill.block_number == decision.block_number == mark.block_number == BLOCK + 3
    assert (fill.size_rao, fill.output_rao, fill.fee_rao) == (expected.size_rao, 2*TAO, 7)
    assert decision.capital_inputs["quote"]["block"] == BLOCK + 3
    assert fill.execution_evidence["clock"] == pricing.CLOCK_VERSION
    assert datetime.fromisoformat(fill.execution_evidence["available_at"]) == at(25)
    assert datetime.fromisoformat(fill.execution_evidence["quoted_at"]) == at(37)
    assert not fill.execution_enabled and not decision.execution_enabled

    # The exit must sell the alpha actually received, not the source-block hypothetical 99 TAO-sized output.
    version = session.get(StrategyVersion, signal.version_id)
    sell = _signal(session, version, life.id, "forward-sell", "SELL", at(48), BLOCK + 4, TAO)
    validate_signal(session, sell.signal_id, "operator", at(1800), at(51))
    _checkpoint(session, BLOCK + 4)
    now[0] = at(62)
    sell_request = request(life, 5, 2*TAO, "alpha_to_tao")
    assert _quote_plan(session, account, config) == [sell_request]
    receipt(session, sell_request, 1_210_000_000, at(61), fee=11)
    assert run_once(session, account.id).processed == 1
    session.commit()
    state = snapshot(session, account.id)
    assert (state.tao_rao, state.realized_tao_rao, state.alpha_rao, state.reserved_rao) == (
        120*TAO + 10_000_000, 10_000_000, {}, 0,
    )
    assert [row.block_number for row in session.scalars(select(PaperFill).order_by(PaperFill.id))] == [BLOCK+3, BLOCK+5]
    assert clock_report(session, account.id)["counts"] == {"timed_receipt": 2}
    # Direct callers retry too, even after expiry and after the sold position is gone.
    now[0] = at(1900)
    again = order_service.propose(session, stored_policy(session.get(PaperWorker, account.id)),
                                  account.id, sell.signal_id, WHEN, TAO)
    sell_order = session.scalars(select(PaperOrder).where(PaperOrder.signal_id == sell.signal_id)).one()
    assert again.decision.decision_id == sell_order.decision_id and again.reason == sell_order.reason
    assert session.scalar(select(func.count()).select_from(PaperOrder)) == 2


def test_same_block_second_buy_can_quote_equity_after_first_fill(market):
    session, account, life, first, now = market
    second = _signal(session, session.get(StrategyVersion, first.version_id), life.id,
                     "forward-buy-second", "BUY", WHEN, BLOCK, TAO)
    validate_signal(session, second.signal_id, "operator", at(1800), at(25))
    receipt(session, request(life, 3), 2*TAO, at(37))
    assert run_once(session, account.id, limit=1).processed == 1
    session.commit()
    mark = session.scalars(select(PaperSnapshot)).one()
    assert (mark.block_number, mark.as_of, mark.equity_tao_rao) == (BLOCK+3, at(37), 120_800_000_000)

    # At second 38 the receipt at 37 is already known, even though both trades use the header at 36.
    now[0] = at(38)
    expected = request(life, 3, size=1_208_000_000)
    assert _quote_plan(session, account, load_config(require_database=False)) == [expected]
    receipt(session, expected, 2*TAO, now[0])
    assert run_once(session, account.id).processed == 1
    assert clock_report(session, account.id)["counts"] == {"timed_receipt": 2}


def test_a_cached_risk_approval_with_an_untimely_receipt_cannot_post_or_tie_up_cash(market, monkeypatch):
    session, account, life, _, _ = market
    receipt(session, request(life, 3), 2*TAO, at(37))
    decide = order_service.paper

    def approval_with_bad_receipt(*args, **kwargs):
        decision = decide(*args, **kwargs)
        evidence = dict(decision.capital_inputs)
        evidence["quote"] = dict(evidence["quote"], quoted_at=at(10).isoformat())
        return replace(decision, capital_inputs=evidence)

    monkeypatch.setattr(order_service, "paper", approval_with_bad_receipt)
    assert run_once(session, account.id).processed == 1
    assert session.scalar(select(PaperOrder.reason)) == "unusable_execution_receipt"
    assert clock_report(session, account.id)["fills"] == 0
    assert snapshot(session, account.id).available_rao == 120*TAO


@pytest.mark.parametrize("bad", ["missing", "prior_block", "later_block", "wrong_size", "wrong_direction", "wrong_model",
                                 "unknown_time", "pre_header", "late", "stale", "missing_fee", "zero_output"])
def test_an_unusable_receipt_never_falls_back_to_another_price(market, bad):
    session, account, life, signal, now = market
    now[0] = at(38)
    offset = {"prior_block": 0, "later_block": 4}.get(bad, 3)
    q = request(life, offset, TAO if bad == "wrong_size" else 1_200_000_000,
                "alpha_to_tao" if bad == "wrong_direction" else "tao_to_alpha")
    if bad != "missing":
        receipt(session, q, 0 if bad == "zero_output" else 2*TAO, at({"pre_header": 35, "late": 80}.get(bad, 37)))
        row = session.get(LiquidityEstimate, (q.lifecycle_id, q.block_number, q.direction, q.size_rao, MODEL_VERSION))
        if bad == "wrong_model":
            row.model_version = "unverified-fixture-model"
        elif bad == "unknown_time":
            row.quoted_at = None
        elif bad == "stale":
            row.stale = True
        elif bad == "missing_fee":
            row.fee_rao = None
    run_once(session, account.id)
    assert not session.scalar(select(func.count()).select_from(PaperFill))
    now[0] = at(73)
    fresh = _quote_plan(session, account, load_config(require_database=False))
    assert all(item.block_number == BLOCK + 6 for item in fresh)
    run_once(session, account.id)
    assert not session.scalar(select(func.count()).select_from(PaperFill))
    state = snapshot(session, account.id)
    assert (state.available_rao, state.reserved_rao, state.alpha_rao) == (120*TAO, 0, {})


def test_a_quote_one_block_behind_the_evaluation_head_still_fills(market):
    session, account, life, _, now = market
    receipt(session, request(life, 3), 2*TAO, at(37))
    now[0] = at(48)
    assert run_once(session, account.id).processed == 1
    fill = session.scalars(select(PaperFill)).one()
    assert fill.block_number == BLOCK + 3
    assert fill.output_rao == 2*TAO
    assert datetime.fromisoformat(fill.execution_evidence["block_time"]) == at(36)
    assert datetime.fromisoformat(fill.execution_evidence["available_at"]) <= at(36)
    assert not fill.execution_enabled


def test_a_quote_older_than_the_fill_age_does_not_fill(market):
    session, account, life, _, now = market
    receipt(session, request(life, 3), 2*TAO, at(37))
    # A price from before the decision is also present and must not be selected.
    receipt(session, request(life, 0), 99*TAO, at(1))
    now[0] = at(36 + 121)
    assert run_once(session, account.id).processed == 0
    assert clock_report(session, account.id)["fills"] == 0
    book = snapshot(session, account.id)
    assert (book.available_rao, book.reserved_rao, book.alpha_rao) == (120*TAO, 0, {})
    receipt(session, request(life, 6), 2*TAO, now[0])
    assert run_once(session, account.id).processed == 1
    fill = session.scalars(select(PaperFill)).one()
    assert fill.block_number == BLOCK + 6
    assert fill.output_rao == 2*TAO
    assert datetime.fromisoformat(fill.execution_evidence["quoted_at"]) == at(36 + 121)
    assert not fill.execution_enabled


def test_a_three_block_slip_inside_the_age_bound_still_fills(market, monkeypatch):
    session, account, life, _, now = market
    receipt(session, request(life, 3), 2*TAO, at(37))
    original = order_service.paper

    def delayed_risk(*args, **kwargs):
        decision = original(*args, **kwargs)
        now[0] = at(73)
        return decision

    monkeypatch.setattr(order_service, "paper", delayed_risk)
    assert run_once(session, account.id).processed == 1
    fill = session.scalars(select(PaperFill)).one()
    assert fill.block_number == BLOCK + 3
    assert fill.output_rao == 2 * TAO
    assert not fill.execution_enabled
    assert snapshot(session, account.id).alpha_rao != {}


@pytest.mark.parametrize(("case", "reason"), [
    ("unsupported", "unsupported_spec"), ("gap", "execution_block_gap"), ("expired", "stale"),
    ("missing_validation", "missing_validation_clock"), ("ended", "inactive_lifecycle"),
])
def test_unproved_execution_records_a_refusal_not_a_fill(market, case, reason):
    session, account, life, signal, now = market
    candidate = session.get(Block, BLOCK + 3)
    if case == "unsupported":
        candidate.spec_version = 999999
    elif case == "gap":
        candidate.parent_hash = "not-the-previous-header"
    elif case == "expired":
        now[0] = signal.expires_at
    elif case == "missing_validation":
        session.delete(session.scalars(select(SignalHistory).where(SignalHistory.state == "ACTIVE")).one())
    elif case == "ended":
        life.ended_block = candidate.block_number
    receipt(session, request(life, 3), 2*TAO, at(37))
    assert run_once(session, account.id).processed == 1
    assert session.scalar(select(PaperAttempt.reason)) == reason
    assert not session.scalar(select(func.count()).select_from(PaperFill))


def test_a_sell_minutes_after_its_block_fills_on_a_fresh_quote(market):
    session, account, life, signal, now = market
    receipt(session, request(life, 3), 2 * TAO, at(37))
    assert run_once(session, account.id).processed == 1
    session.commit()
    parent = session.get(Block, BLOCK + 6)
    for step in range(7, 31):
        header = Block(
            block_number=BLOCK + step,
            block_hash=f"forward-{step}",
            parent_hash=parent.block_hash,
            block_time=at(step * 12),
            spec_version=493,
            source="live",
        )
        session.add(header)
        session.add(SubnetPoolSnapshot(
            block_number=header.block_number, lifecycle_id=life.id,
            tao_reserve_rao=1000 * TAO, alpha_reserve_rao=1000 * TAO, spot_price_rao=TAO,
        ))
        parent = header
    version = session.get(StrategyVersion, signal.version_id)
    sell = _signal(session, version, life.id, "forward-sell-late", "SELL", at(48), BLOCK + 4, TAO)
    validate_signal(session, sell.signal_id, "operator", at(4000), at(51))
    _checkpoint(session, BLOCK + 4)
    # The sell block itself is before validation. Its price must not close the position.
    receipt(session, request(life, 4, 2 * TAO, "alpha_to_tao"), 50 * TAO, at(49))
    now[0] = at(30 * 12 + 1)
    fresh = request(life, 30, 2 * TAO, "alpha_to_tao")
    assert _quote_plan(session, account, load_config(require_database=False)) == [fresh]
    receipt(session, fresh, 1_050_000_000, now[0], fee=9)
    assert run_once(session, account.id).processed == 1
    session.commit()
    sold = session.scalars(select(PaperFill).where(PaperFill.direction == "alpha_to_tao")).one()
    assert sold.block_number == BLOCK + 30
    assert (sold.size_rao, sold.output_rao, sold.fee_rao) == (2 * TAO, 1_050_000_000, 9)
    assert datetime.fromisoformat(sold.execution_evidence["block_time"]) == at(360)
    assert datetime.fromisoformat(sold.execution_evidence["available_at"]) >= at(51)
    assert not sold.execution_enabled
    state = snapshot(session, account.id)
    assert state.alpha_rao == {}
    assert state.execution_enabled is False


def test_a_finalized_head_about_forty_seconds_old_still_fills(market):
    session, account, life, _, now = market
    for step in range(4, 7):
        header = session.get(Block, BLOCK + step)
        header.block_time = at(10_000 + step)
    session.flush()
    receipt(session, request(life, 0), 99 * TAO, at(1))
    receipt(session, request(life, 3, size=TAO), 99 * TAO, at(76))
    now[0] = at(76)
    assert run_once(session, account.id).processed == 0
    assert not session.scalar(select(func.count()).select_from(PaperFill))
    receipt(session, request(life, 3), 2 * TAO, at(76))
    assert run_once(session, account.id).processed == 1
    fill = session.scalars(select(PaperFill)).one()
    assert fill.block_number == BLOCK + 3
    assert fill.output_rao == 2 * TAO
    assert datetime.fromisoformat(fill.execution_evidence["block_time"]) == at(36)
    assert datetime.fromisoformat(fill.execution_evidence["available_at"]) <= at(36)
    assert not fill.execution_enabled


def test_a_held_sell_fills_when_the_stored_head_is_forty_seconds_old(market):
    session, account, life, signal, now = market
    receipt(session, request(life, 3), 2 * TAO, at(37))
    assert run_once(session, account.id).processed == 1
    session.commit()
    later = session.get(Block, BLOCK + 6)
    later.block_time = at(10_000)
    session.flush()
    version = session.get(StrategyVersion, signal.version_id)
    sell = _signal(session, version, life.id, "forward-sell-finalized", "SELL", at(48), BLOCK + 4, TAO)
    validate_signal(session, sell.signal_id, "operator", at(4000), at(51))
    _checkpoint(session, BLOCK + 5)
    receipt(session, request(life, 4, 2 * TAO, "alpha_to_tao"), 50 * TAO, at(49))
    now[0] = at(100)
    fresh = request(life, 5, 2 * TAO, "alpha_to_tao")
    assert _quote_plan(session, account, load_config(require_database=False)) == [fresh]
    receipt(session, fresh, 1_050_000_000, now[0], fee=9)
    assert run_once(session, account.id).processed == 1
    sold = session.scalars(select(PaperFill).where(PaperFill.direction == "alpha_to_tao")).one()
    assert sold.block_number == BLOCK + 5
    assert sold.output_rao == 1_050_000_000
    assert datetime.fromisoformat(sold.execution_evidence["block_time"]) == at(60)
    assert datetime.fromisoformat(sold.execution_evidence["available_at"]) >= at(51)
    assert not sold.execution_enabled
    assert snapshot(session, account.id).alpha_rao == {}


def test_a_stored_head_ten_minutes_old_does_not_fill(market):
    session, account, life, _, now = market
    for step in range(4, 7):
        session.get(Block, BLOCK + step).block_time = at(20_000 + step)
    session.flush()
    now[0] = at(36 + 600)
    receipt(session, request(life, 3), 2 * TAO, now[0])
    assert run_once(session, account.id).processed == 0
    assert not session.scalar(select(func.count()).select_from(PaperFill))
    now[0] = now[0] + timedelta(minutes=10)
    assert run_once(session, account.id).processed == 1
    assert session.scalar(select(PaperOrder.reason)) == "missed_execution_window"
    assert not session.scalar(select(func.count()).select_from(PaperFill))


def test_a_delayed_buy_fills_the_quote_from_the_block_that_sized_it(market, monkeypatch):
    session, account, life, _, now = market
    head = BLOCK + 6
    quoted = BLOCK + 3

    def drifted(block: int) -> int:
        return 1_200_000_000 + 6 * (head - int(block))

    from app.paper.capital import assess_purchase as real_assess
    from app.paper.capital import quote_evidence

    def sizing(session, account_id, signal, policy, *, current=None, evaluated_at=None):
        plan, _needed = real_assess(
            session, account_id, signal, policy, current=current, evaluated_at=evaluated_at,
        )
        size = drifted(signal.as_of_block)
        exact = session.get(LiquidityEstimate, (signal.lifecycle_id, int(signal.as_of_block), "tao_to_alpha", size, MODEL_VERSION))
        inputs = dict(plan.inputs)
        if exact is not None and not exact.stale and exact.quoted_at is not None:
            inputs["quote"] = quote_evidence(exact)
            inputs["ceiling_quote"] = quote_evidence(exact)
            return replace(plan, reason=None, size_rao=size, target_rao=size, inputs=inputs), []
        return replace(plan, reason="no_quote", size_rao=None, target_rao=size), [
            QuoteRequest(signal.lifecycle_id, signal.netuid, int(signal.as_of_block), "tao_to_alpha", size),
        ]

    monkeypatch.setattr(order_service, "assess_purchase", sizing)
    receipt(session, request(life, 3, size=drifted(quoted)), 2 * TAO, at(37))
    # The head's own size has no quote. A quote of that other size must not be used.
    receipt(session, request(life, 6, size=drifted(head)), 9 * TAO, at(73))
    session.get(LiquidityEstimate, (life.id, head, "tao_to_alpha", drifted(head), MODEL_VERSION)).stale = True
    now[0] = at(73)
    assert run_once(session, account.id).processed == 1
    fill = session.scalars(select(PaperFill)).one()
    assert fill.block_number == quoted
    assert fill.size_rao == drifted(quoted)
    assert fill.output_rao == 2 * TAO
    assert not fill.execution_enabled


def test_stale_and_early_quotes_do_not_fill_a_delayed_buy(market):
    session, account, life, _, now = market
    receipt(session, request(life, 3), 2 * TAO, at(37))
    stored = session.get(LiquidityEstimate, (life.id, BLOCK + 3, "tao_to_alpha", 1_200_000_000, MODEL_VERSION))
    stored.stale = True
    now[0] = at(73)
    assert run_once(session, account.id).processed == 0
    assert not session.scalar(select(func.count()).select_from(PaperFill))

    stored.stale = False
    stored.quoted_at = at(1)
    assert run_once(session, account.id).processed == 0
    assert not session.scalar(select(func.count()).select_from(PaperFill))

    early = request(life, 1)
    receipt(session, early, 2 * TAO, at(20))
    assert run_once(session, account.id).processed == 0
    assert not session.scalar(select(func.count()).select_from(PaperFill))
    assert snapshot(session, account.id).execution_enabled is False


def test_admits_a_pin_several_blocks_behind_the_head_inside_the_age_bound(market, monkeypatch):
    session, _, life, _, now = market
    now[0] = at(73)

    def pin(block: int, observed):
        header = session.get(Block, block)
        return pricing.ExecutionPin(
            "admit", "BUY", life.id, life.netuid, BLOCK, WHEN, WHEN, WHEN, at(25),
            block, header.block_time, header.block_hash, TAO, observed, at(1800),
        )

    for behind in (3, 8):
        assert pricing.admits(session, pin(BLOCK + 6 - behind, at(73)), at(73))
    assert not pricing.admits(session, pin(BLOCK + 3, at(36 + 121)), at(36 + 121))
    monkeypatch.setenv("BTIS_PAPER_QUOTE_BLOCK_TOLERANCE", "2")
    assert not pricing.admits(session, pin(BLOCK + 3, at(73)), at(73))
    assert pricing.admits(session, pin(BLOCK + 5, at(73)), at(73))


def test_plan_fetch_then_a_pass_fills_after_the_head_advances_three_blocks(market):
    session, account, life, _, now = market
    config = load_config(require_database=False)
    now[0] = at(37)
    plan = _quote_plan(session, account, config)
    assert plan == [request(life, 3)]
    receipt(session, plan[0], 2 * TAO, now[0])
    now[0] = at(73)
    assert run_once(session, account.id).processed == 1
    fill = session.scalars(select(PaperFill)).one()
    assert fill.block_number == BLOCK + 3
    assert fill.size_rao == plan[0].size_rao
    assert fill.output_rao == 2 * TAO
    assert not fill.execution_enabled


def test_no_quote_for_more_than_600_seconds_is_missed_execution_window(market):
    session, account, life, _, now = market
    now[0] = at(36 + 600)
    receipt(session, request(life, 3), 2 * TAO, now[0])
    assert run_once(session, account.id).processed == 0
    assert not session.scalar(select(func.count()).select_from(PaperFill))
    now[0] = now[0] + timedelta(seconds=600)
    assert run_once(session, account.id).processed == 1
    assert session.scalar(select(PaperOrder.reason)) == "missed_execution_window"
    assert not session.scalar(select(func.count()).select_from(PaperFill))
    assert snapshot(session, account.id).execution_enabled is False


def test_a_sell_still_fills_its_held_alpha(market):
    session, account, life, signal, now = market
    receipt(session, request(life, 3), 2 * TAO, at(37))
    assert run_once(session, account.id).processed == 1
    session.commit()
    version = session.get(StrategyVersion, signal.version_id)
    sell = _signal(session, version, life.id, "held-alpha-sell", "SELL", at(48), BLOCK + 4, TAO)
    validate_signal(session, sell.signal_id, "operator", at(1800), at(51))
    _checkpoint(session, BLOCK + 4)
    now[0] = at(62)
    sell_request = request(life, 5, 2 * TAO, "alpha_to_tao")
    assert _quote_plan(session, account, load_config(require_database=False)) == [sell_request]
    receipt(session, sell_request, 1_210_000_000, at(61), fee=11)
    assert run_once(session, account.id).processed == 1
    sold = session.scalars(select(PaperFill).where(PaperFill.direction == "alpha_to_tao")).one()
    assert sold.block_number == BLOCK + 5
    assert sold.size_rao == 2 * TAO
    assert not sold.execution_enabled
    assert snapshot(session, account.id).alpha_rao == {}


def test_a_lagging_head_does_not_stall_a_missed_fill(market, monkeypatch):
    session, account, _, _, now = market
    now[0] = at(76)

    def missed(*_args, **_kwargs):
        return None, "missed_execution_window"

    monkeypatch.setattr("app.paper.signal.pricing.execution_market", missed)
    result = run_once(session, account.id)
    assert result.processed == 1
    assert result.last_block is not None
    assert session.scalar(select(PaperOrder.reason)) == "missed_execution_window"
    assert not session.scalar(select(func.count()).select_from(PaperFill))
