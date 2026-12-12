"""End-to-end monitor on private fixture schemas, including a real server-enforced read-only transaction."""

import json
import os
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.analytics.correlation import REGIME_VERSION
from app.analytics.liquidity import MODEL_VERSION
from app.analytics.pipeline import HEALTH_PREFIX, REGIMES, TRADES
from app.database.models import Block, CollectionCheckpoint, LiquidityEstimate, MarketRegime, SubnetLifecycle, SystemHealth
from app.database.models.btps import PaperAccount, PaperAttempt, PaperEntry, PaperFill, PaperOrder, PaperReservation, PaperWorker
from app.database.models.btrs import RiskDecision
from app.database.models.btss import SignalHistory, StrategyCheckpoint, StrategyRun
from app.monitoring import daily, desktop
from app.monitoring.daily_data import warehouse_period
from app.monitoring.daily_paper import account_period
from app.risk.decision import Policy
from app.risk.store import ensure_policy
from app.strategy.registry import CONSUMER
from tests.test_daily_monitoring import DAY, START
from tests.test_paper_capital import LIMITS
from tests.test_paper_capital_postgres import _test_store
from tests.test_paper_exit_gates import _signal, _version
from tests.test_paper_recheck import _lifecycles

END = START + DAY
SECOND = timedelta(seconds=1)


def _order(session, account, life, version, name, side, block, stamp, *, tao=None, alpha=None):
    signal = _signal(session, version, life.id, name, side, stamp, block)
    order = PaperOrder(account_id=account.id, order_key=name, signal_id=name, status="rejected" if tao is None else "filled",
                       action=side, reason="reentry_cooldown" if tao is None else "approved", created_at=stamp, execution_enabled=False)
    session.add(order)
    session.flush()
    if tao is not None:
        session.add(PaperEntry(account_id=account.id, kind="buy" if side == "BUY" else "sell", ref=name,
                               lifecycle_id=life.id, tao_rao=tao, alpha_rao=alpha, created_at=stamp))
        session.add(PaperFill(order_id=order.id, block_number=block, direction="tao_to_alpha" if side == "BUY" else "alpha_to_tao",
                              size_rao=tao if side == "BUY" else alpha, output_rao=alpha if side == "BUY" else tao,
                              fee_rao=3, execution_enabled=False))
    return signal


def _seed(session):
    before = START - 2 * DAY
    account = PaperAccount(name="monitor-fixture", initial_tao_rao=10_000, opened_at=before, created_at=before,
                           statement="synthetic", execution_enabled=False)
    session.add(account)
    session.flush()
    session.add(PaperEntry(account_id=account.id, ref="opening", kind="deposit", tao_rao=10_000, created_at=before))
    capital = Policy(capital=replace(LIMITS, reserve_fraction=Decimal("0.25")), risk_budget=Decimal("0.02"), stop_distance=Decimal("0.1"))
    session.add(PaperWorker(account_id=account.id, requested_rao=10, status="paused", execution_enabled=False,
                            updated_at=before, capital_policy=capital.capital_document()))
    target, peer = _lifecycles(session, 90)
    version = _version(session, "synthetic-momentum")
    version.created_at = before
    run = session.scalar(select(StrategyRun).where(StrategyRun.version_id == version.id))
    run.evaluated_at = START
    first = _order(session, account, target, version, "first", "BUY", 100, START - 600 * SECOND, tao=1000, alpha=500)
    _order(session, account, target, version, "partial", "REDUCE", 105, START, tao=180, alpha=100)
    sell = _order(session, account, target, version, "exit", "SELL", 106, START + SECOND, tao=700, alpha=400)
    rejected = _order(session, account, target, version, "blocked", "BUY", 106, START + SECOND)
    _order(session, account, target, version, "again", "BUY", 107, START + 2 * SECOND, tao=500, alpha=100)
    pending = _signal(session, version, peer.id, "pending-buy", "BUY", START + 4 * SECOND, 107)
    session.add(PaperOrder(account_id=account.id, order_key="pending-buy", signal_id=pending.signal_id, status="reserved",
                           action="BUY", reason="no_quote", created_at=START + 4 * SECOND, execution_enabled=False))
    opening_run = StrategyRun(version_id=version.id, evaluated_at=START - 601 * SECOND, status="completed")
    session.add(opening_run)
    session.flush()
    first.run_id = opening_run.id
    session.add(PaperAttempt(account_id=account.id, signal_id=rejected.signal_id, block_number=106, reason="reentry_cooldown", created_at=START + SECOND))
    session.add(SignalHistory(signal_id=first.signal_id, state="ACTIVE", reason="validated by fixture", effective_at=START))
    session.add(SignalHistory(signal_id=rejected.signal_id, state="ACTIVE", reason="validated by fixture", effective_at=END))
    # Backdated signal.as_of must not count a production/evaluation from tomorrow.
    version2 = _version(session, "future-strategy")
    later = session.scalar(select(StrategyRun).where(StrategyRun.version_id == version2.id))
    later.evaluated_at = END
    future = _signal(session, version2, peer.id, "future", "BUY", START, 108)
    policy = ensure_policy(session, Policy())
    for signal, amount, when in ((pending, 90, START + 4 * SECOND), (sell, 400, START), (future, 9999, END)):
        session.add(RiskDecision(decision_id=signal.signal_id, paper_account_id=account.id, policy_id=policy.id,
                                 signal_id=signal.signal_id, lifecycle_id=signal.lifecycle_id, netuid=signal.netuid,
                                 block_number=signal.as_of_block, action=signal.action, verdict="APPROVE", reason="fixture",
                                 reasons=["fixture"], permitted_rao=amount, evaluated_at=when, created_at=when, execution_enabled=False))
        session.add(PaperReservation(account_id=account.id, signal_id=signal.signal_id, decision_id=signal.signal_id,
                                     policy_version=policy.version, permitted_rao=amount, expires_at=END + DAY))
    for height, stamp in ((101, START), (108, END)):
        session.add(Block(block_number=height, block_hash=f"fixture-{height}", block_time=stamp - 20 * SECOND,
                          inserted_at=stamp - 18 * SECOND, source="live"))
        session.add(SystemHealth(process="live", sampled_at=stamp - SECOND, chain_connected=True, database_ok=True,
                                 finalized_height=height, committed_height=height, lag_blocks=0))
        session.add(LiquidityEstimate(lifecycle_id=target.id, block_number=height, direction="alpha_to_tao",
                                      size_rao=500 if height == 101 else 100, model_version=MODEL_VERSION,
                                      fee_rao=7, output_rao=900 if height == 101 else 450,
                                      quoted_at=stamp - 4 * SECOND, stale=False))
    session.add(SystemHealth(process=HEALTH_PREFIX + REGIMES, sampled_at=START - 700 * SECOND,
                             committed_height=100, database_ok=True))
    session.add(MarketRegime(scope="subnet", lifecycle_id=target.id, as_of_block=100, model_version=REGIME_VERSION, label="bearish"))
    session.add(MarketRegime(scope="subnet", lifecycle_id=target.id, as_of_block=109, model_version=REGIME_VERSION, label="bullish"))
    session.add(CollectionCheckpoint(stream=TRADES, last_block=9999, updated_at=END))
    session.add(SystemHealth(process=HEALTH_PREFIX + TRADES, sampled_at=END - SECOND, committed_height=103, database_ok=True))
    session.add(StrategyCheckpoint(consumer=CONSUMER, watermark_block=106, updated_at=END - SECOND))
    session.add(Block(block_number=105, block_hash="delayed", block_time=START + SECOND, inserted_at=START + 600 * SECOND, source="live"))
    session.add(Block(block_number=107, block_hash="late-backfill", block_time=START + 3 * SECOND, inserted_at=END, source="backfill"))
    session.add(LiquidityEstimate(lifecycle_id=peer.id, block_number=100, direction="tao_to_alpha", size_rao=1,
                                  model_version=MODEL_VERSION, quoted_at=START, stale=True))
    session.flush()
    return account.id, target.id


@pytest.fixture
def store():
    with _test_store() as engine:
        with Session(engine) as session, session.begin():
            account_id, life = _seed(session)
        yield engine, account_id, life


def test_report_cli_round_trip_with_scoped_records_and_two_cutoffs(store, tmp_path, monkeypatch, capsys):
    engine, account, life = store
    url = os.environ["BTIS_TEST_DATABASE_URL"]
    monkeypatch.setattr(daily, "paper_database_url", lambda: url)
    monkeypatch.setattr(daily, "live_read_database_url", lambda: url)
    # Only map the fixture schemas; connections and read-only enforcement are the real CLI's.
    original = daily.read_session

    @contextmanager
    def mapped(url):
        with original(url) as session:
            session.connection().execution_options(schema_translate_map=engine.get_execution_options()["schema_translate_map"])
            assert session.connection().exec_driver_sql("SHOW transaction_read_only").scalar_one() == "on"
            yield session

    monkeypatch.setattr(daily, "read_session", mapped)
    # Host observations for this fixture must not describe a developer's machine.
    def no_system_manager(*args, **kwargs):
        raise OSError("fixture host")
    monkeypatch.setattr(desktop.subprocess, "run", no_system_manager)
    args = ["--date", START.date().isoformat(), "--account-id", str(account), "--log-dir", str(tmp_path),
            "--output-dir", str(tmp_path), "--turnover-alert-bps", "1000", "--concentration-alert-bps", "400"]
    assert daily.main(args) == 0
    report = json.loads(next(tmp_path.glob("btis-daily-*.json")).read_text())
    assert ".json" in capsys.readouterr().out
    current, prior = report["current"], report["prior"]
    pm = {k: v["value"] for k, v in current["paper"]["metrics"].items()}
    expected = dict(initial_capital_rao=10000, protected_reserve_rao=2500, cash_rao=9380, reserved_buy_cash_rao=90,
                    available_cash_rao=9290, open_positions=1, realized_pnl_rao=-120, unrealized_pnl_rao=-50,
                    net_pnl_rao=-170, period_net_pnl_rao=-70, equity_rao=9830, observed_drawdown_rao=170,
                    buy_attempts=3, sell_attempts=2, orders=5, buy_fills=1, sell_fills=2, round_trips=1,
                    closed_net_pnl_rao=-120, rejected_orders=1, cooldown_blocks=1, turnover_rao=1380,
                    same_block_reentries=1, delayed_reentries=1, cooldown_fill_violations=1)
    for key, value in expected.items():
        assert pm[key] == value, key
    assert prior["paper"]["metrics"]["equity_rao"]["value"] == 9900
    assert report["delta_current_minus_prior"]["paper"]["equity_rao"] == -70
    attribution = current["paper"]["attribution"]
    assert attribution["by"]["entry_strategy"]["synthetic-momentum@0"]["net_pnl_rao"] == -120
    assert attribution["by"]["entry_regime"]["bearish"]["round_trips"] == 1
    assert attribution["by"]["holding_blocks"]["6"]["round_trips"] == 1
    assert len(attribution["closed_cycles"][0]["entry_ids"]) == 3
    assert current["paper"]["marks"][0]["quote_key"] == [life, 108, "alpha_to_tao", 100, MODEL_VERSION]
    dm = {k: v["value"] for k, v in current["warehouse"]["metrics"].items()}
    assert (dm["finalized_chain_head"], dm["collector_lag_blocks"], dm["analytics_trades_checkpoint_lag_blocks"],
            dm["strategies_checkpoint_lag_blocks"]) == (108, 0, 5, 2)
    assert (dm["observed_blocks"], dm["missing_interior_blocks"], dm["missing_between_sampled_heads"], dm["delayed_block_observations"]) == (2, 2, 5, 1)
    assert (dm["stale_quotes"], dm["signals_validated"], dm["signals_generated"]) == (1, 1, 5)
    assert {code for code, row in current["alerts"].items() if row["state"] == "triggered"} == {
        "cooldown_violation", "excessive_concentration", "abnormal_turnover", "stale_quotes", "negative_expectancy", "missing_chain_data"}
    assert current["alerts"]["database_interruptions"]["state"] == "unknown"
    assert report["execution_enabled"] is False


@pytest.mark.parametrize("failure", [
    "stale", "late_quote", "nonfinite_value", "nonfinite_fee", "nonfinite_slippage", "nonfinite_impact",
    "wrong_size", "old_head", "ended_lifecycle",
])
def test_uncertain_liquidation_preserves_cash_not_fictitious_equity(store, failure):
    engine, account, life = store
    with Session(engine) as session:
        quote = session.get(LiquidityEstimate, (life, 108, "alpha_to_tao", 100, MODEL_VERSION))
        if failure == "stale":
            quote.stale = True
        elif failure == "late_quote":
            quote.quoted_at = END
        elif failure == "nonfinite_value":
            quote.output_rao = Decimal("NaN")
        elif failure == "nonfinite_fee":
            quote.fee_rao = Decimal("NaN")
        elif failure == "nonfinite_slippage":
            quote.slippage_rao = Decimal("NaN")
        elif failure == "nonfinite_impact":
            quote.price_impact = Decimal("NaN")
        elif failure == "wrong_size":
            quote.size_rao = 99
        elif failure == "old_head":
            session.get(SystemHealth, ("live", END - SECOND)).sampled_at = END - 100 * SECOND
        else:
            session.get(SubnetLifecycle, life).ended_block = 108
        session.flush()
        report = account_period(session, account, START, END, 900)
        pm = report["metrics"]
        for key in ("equity_rao", "net_pnl_rao", "observed_drawdown_rao", "largest_subnet_bps", "unrealized_pnl_rao"):
            assert pm[key]["value"] is None
        assert pm["cash_rao"]["value"] == 9380 and pm["realized_pnl_rao"]["value"] == -120
        assert report["marks"][0]["withheld_reason"] is not None
        if failure == "late_quote":
            assert report["marks"][0]["quoted_at"] is None


def test_actual_monitor_transaction_refuses_table_writes(store):
    engine, _, _ = store
    with pytest.raises(DBAPIError) as denied, daily.read_session(os.environ["BTIS_TEST_DATABASE_URL"]) as session:
        connection = session.connection()
        assert connection.exec_driver_sql("SHOW transaction_isolation").scalar_one() == "repeatable read"
        connection.execution_options(schema_translate_map=engine.get_execution_options()["schema_translate_map"])
        # Zero matching rows; PostgreSQL still rejects the statement before execution.
        session.execute(PaperEntry.__table__.update().where(PaperEntry.id == -1).values(ref="never"))
    assert denied.value.orig.sqlstate == "25006"


def test_external_cash_is_not_profit_and_other_accounts_are_never_pooled(store):
    engine, account, _ = store
    with Session(engine) as session:
        second = PaperAccount(name="other", initial_tao_rao=75000, statement="fixture", opened_at=START,
                              created_at=START, execution_enabled=False)
        session.add(second)
        session.flush()
        for owner, ref, kind, amount in ((second.id, "opening", "deposit", 75000),
                                          (account, "in", "deposit", 7000), (account, "out", "withdraw", 1500)):
            session.add(PaperEntry(account_id=owner, ref=ref, kind=kind, tao_rao=amount, created_at=START + 10 * SECOND))
        session.flush()
        pm = account_period(session, account, START, END, 900)["metrics"]
        assert pm["cash_rao"]["value"] == 14_880 and pm["period_net_pnl_rao"]["value"] == -70
        other = account_period(session, second.id, START, END, 900)
        assert other["metrics"]["equity_rao"]["value"] == 75_000 and other["metrics"]["net_pnl_rao"]["value"] == 0
        assert other["net_expectancy"] is None and other["metrics"]["protected_reserve_rao"]["value"] is None
        absent = account_period(session, second.id, START - DAY, START, 900)
        assert absent["status"] == "account_not_observed" and absent["metrics"]["cash_rao"]["value"] is None


def test_ambiguous_release_time_and_tampered_percentage_policy_do_not_create_cash(store):
    engine, account, _ = store
    with Session(engine) as session:
        pending = session.scalar(select(PaperReservation).where(PaperReservation.decision_id == "pending-buy"))
        pending.released_at = START + 3 * SECOND
        worker = session.get(PaperWorker, account)
        worker.capital_policy = {**worker.capital_policy, "version": "unverified"}
        session.flush()
        pm = account_period(session, account, START, END, 900)["metrics"]
        for name in ("protected_reserve_rao", "reserved_buy_cash_rao", "available_cash_rao"):
            assert pm[name]["value"] is None
        assert pm["cash_rao"]["value"] == 9380


def test_valid_fill_without_contemporaneous_strategy_lineage_keeps_profit_unattributed(store):
    engine, account, _ = store
    with Session(engine) as session:
        run = session.scalar(select(StrategyRun).where(StrategyRun.evaluated_at == START - 601 * SECOND))
        run.evaluated_at = START  # after the opening fill
        session.flush()
        report = account_period(session, account, START, END, 900)
        assert report["attribution"]["by"]["entry_strategy"] == {"unknown": {"round_trips": 1, "net_pnl_rao": -120}}


def test_contiguous_visible_rows_do_not_disprove_a_missing_prefix(store):
    engine, _, _ = store
    with Session(engine) as session:
        session.get(Block, 105).inserted_at = END
        session.flush()
        data, _ = warehouse_period(session, START, END)
        assert data["missing_interior_blocks"]["value"] == 0
        assert data["missing_between_sampled_heads"]["value"] == 6
        period = {"paper": {"metrics": {}}, "warehouse": {"status": "ok", "metrics": data}, "services": {}}
        policy = {"turnover_alert_bps": 10000, "concentration_alert_bps": 2500}
        assert daily.alerts(period, policy)["missing_chain_data"]["state"] == "triggered"
