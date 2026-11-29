"""Historical simulation run. Decisions use stored rows at or before each point; fills use stored runtime quotes."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, fields
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.accounting.ledger import Ledger
from app.backtesting.adapters.btss import BtssStrategyAdapter
from app.backtesting.execution.runtime_quote import MODEL_VERSION, QuotedFill, QuoteRequest, StoredQuote, settle_quote
from app.backtesting.metrics import ClosedTrade, EquityPoint, Performance, measure
from app.backtesting.risk import RiskOrder, RiskPolicy, check_order
from app.backtesting.warehouse import DATASET_VERSION, DecisionPoint, RunSpec, Window, load, run_key, stored_quotes
from app.blockchain.spec_gate import supported_versions
from app.config.settings import Settings
from app.core.errors import ConfigError
from app.database.models.base import RAO_PER_TAO
from app.database.models.btss import StrategyCheckpoint, StrategySignal, StrategyVersion
from app.database.models.btbs import (
    BacktestDataManifest,
    BacktestEquityPoint,
    BacktestFill,
    BacktestLedgerEntry,
    BacktestMetric,
    BacktestOrder,
    BacktestPosition,
    BacktestRun,
    BacktestStrategyVersion,
    BacktestWarning,
)
from app.strategy.eligibility import ineligibility
from app.strategy.publish import research_registry
from app.strategy.registry import CONSUMER

RUNNER_VERSION = "btbs-runner-v2"
FIDELITY = "quoted-warehouse-replay"
METRICS_VERSION = "btbs-metrics-v1"
STATEMENT = (
    "Simulation on recorded blocks with stored runtime quotes. "
    "Not a trading instruction and not a performance claim. execution_enabled is false."
)
CHILD_TABLES = (
    "DELETE FROM btbs.backtest_fills WHERE order_id IN (SELECT id FROM btbs.backtest_orders WHERE run_id = %s)",
    "DELETE FROM btbs.backtest_ledger_entries WHERE run_id = %s",
    "DELETE FROM btbs.backtest_orders WHERE run_id = %s",
    "DELETE FROM btbs.backtest_positions WHERE run_id = %s",
    "DELETE FROM btbs.backtest_equity_points WHERE run_id = %s",
    "DELETE FROM btbs.backtest_metrics WHERE run_id = %s",
    "DELETE FROM btbs.backtest_warnings WHERE run_id = %s",
    "DELETE FROM btbs.backtest_data_manifests WHERE run_id = %s",
    "DELETE FROM btbs.backtest_strategy_versions WHERE run_id = %s",
)


class DuplicateRun(Exception):
    """A run with the same key is already running."""

    def __init__(self, run_id: int, status: str) -> None:
        self.run_id = run_id
        self.status = status
        super().__init__(f"run {run_id} with the same inputs is {status}")


@dataclass(frozen=True)
class StoredDecision:
    """The stored BTSS action at one lifecycle and block. None means the stored rows disagree."""

    action: str | None


@dataclass(frozen=True)
class Prepared:
    spec: RunSpec
    strategy: object
    config_hash: str
    window: Window
    key: str
    policy: RiskPolicy
    snapshot: dict


@dataclass
class OrderRecord:
    ref: str
    signal_id: str
    lifecycle_id: int
    netuid: int
    point: DecisionPoint
    action: str
    size_rao: int | None
    status: str
    reason: str | None
    explanation: str
    fill: QuotedFill | None = None


@dataclass
class Simulation:
    missing: tuple[QuoteRequest, ...] = ()
    orders: list[OrderRecord] = field(default_factory=list)
    ledger: Ledger = field(default_factory=Ledger)
    equity: list[tuple[DecisionPoint, int | None, int]] = field(default_factory=list)
    closed: list[ClosedTrade] = field(default_factory=list)
    realized: dict[int, int] = field(default_factory=dict)
    tallies: Counter = field(default_factory=Counter)
    warnings: list[tuple[str, str]] = field(default_factory=list)
    final_value_rao: int | None = None
    performance: Performance | None = None


def prepare(session: Session, settings: Settings, spec: RunSpec, *, quote_policy: str = "runtime_fetch") -> Prepared:
    """Validate the request and read the range. An invalid request raises before any row is written."""
    if quote_policy not in {"runtime_fetch", "stored_only"}:
        raise ConfigError(f"unknown quote policy {quote_policy!r}")
    entry = research_registry()._entries.get(spec.strategy)
    if entry is None:
        raise ConfigError(f"unknown strategy {spec.strategy!r}")
    strategy = entry.strategy
    config_hash = strategy.validate_config(dict(spec.config))
    if not spec.netuids:
        raise ConfigError("at least one netuid is required")
    if spec.capital_rao <= 0:
        raise ConfigError("initial capital must be positive")
    sizes = {size * RAO_PER_TAO for size in settings.quotes.sizes_tao}
    if spec.order_size_rao not in sizes:
        raise ConfigError(f"order size must be one of quotes.sizes_tao {settings.quotes.sizes_tao} TAO")
    spec = RunSpec(
        spec.strategy, dict(spec.config), tuple(sorted(set(spec.netuids))), spec.from_block, spec.to_block,
        spec.capital_rao, spec.order_size_rao, spec.seed,
    )
    btbs = settings.btbs
    window = load(session, spec, interval=btbs.bar_interval, history_bars=btbs.history_bars)
    risk = btbs.risk
    policy = RiskPolicy(
        max_order_tao_rao=_rao(risk.max_order_tao),
        max_positions=risk.max_positions,
        max_concentration_bps=risk.max_concentration_bps,
        max_drawdown_tao_rao=_rao(risk.max_drawdown_tao),
        max_loss_tao_rao=_rao(risk.max_loss_tao),
        enforce_reserve=risk.enforce_reserve,
    )
    snapshot = {
        "runner": RUNNER_VERSION,
        "bar_interval": btbs.bar_interval,
        "history_bars": btbs.history_bars,
        "risk": risk.model_dump(mode="json"),
        "risk_free_per_period": None if btbs.risk_free_per_period is None else str(btbs.risk_free_per_period),
        "quote_policy": quote_policy,
    }
    key = run_key(
        spec,
        strategy_version=strategy.version,  # type: ignore[attr-defined]
        config_hash=config_hash,
        settings_snapshot=snapshot,
        checksum=window.checksum,
    )
    return Prepared(spec, strategy, config_hash, window, key, policy, snapshot)


def claim(session: Session, prepared: Prepared, *, now: datetime, retry: bool = False, commit: str | None = None) -> tuple[BacktestRun, bool]:
    """Return the run row and whether this call should execute it. The same key never gets a second row."""
    existing = session.scalars(select(BacktestRun).where(BacktestRun.run_key == prepared.key)).first()
    if existing is not None:
        if existing.status == "running" and not retry:
            raise DuplicateRun(existing.id, existing.status)
        if existing.status == "completed" or not retry:
            return existing, False
        connection = session.connection()
        for statement in CHILD_TABLES:
            connection.exec_driver_sql(statement, (existing.id,))
        existing.status = "running"
        existing.started_at = now
        existing.completed_at = None
        existing.error = None
        existing.final_value_rao = existing.net_pnl_rao = existing.total_return = None
        session.flush()
        return existing, True
    spec = prepared.spec
    specs = prepared.window.specs
    single = specs[0] if len(specs) == 1 else None
    run = BacktestRun(
        status="running",
        fidelity_label=FIDELITY,
        started_at=now,
        config_hash=prepared.config_hash,
        code_commit=commit,
        seed=spec.seed,
        network="finney",
        spec_version=single,
        supported_parser=single is not None and single in supported_versions(),
        execution_enabled=False,
        result_is_performance=False,
        statement=STATEMENT,
        run_key=prepared.key,
        strategy=spec.strategy,
        strategy_version=prepared.strategy.version,  # type: ignore[attr-defined]
        strategy_config=dict(spec.config),
        netuids=list(spec.netuids),
        from_block=spec.from_block,
        to_block=spec.to_block,
        initial_capital_rao=Decimal(spec.capital_rao),
        order_size_rao=Decimal(spec.order_size_rao),
        execution_model=MODEL_VERSION,
    )
    session.add(run)
    session.flush()
    return run, True


def strategy_watermark(session: Session) -> int | None:
    """The committed `btss_registry` block, or None when that checkpoint was never stored."""
    row = session.get(StrategyCheckpoint, CONSUMER)
    if row is None or row.watermark_block is None:
        return None
    return row.watermark_block


def load_stored_actions(session: Session, strategy: str, from_block: int, to_block: int) -> dict[tuple[int, int], StoredDecision]:
    """Stored actions for this strategy inside the range. A block with two different actions stays ambiguous."""
    rows = session.execute(
        select(StrategySignal.lifecycle_id, StrategySignal.as_of_block, StrategySignal.action)
        .join(StrategyVersion, StrategyVersion.id == StrategySignal.version_id)
        .where(
            StrategyVersion.strategy_id == strategy,
            StrategySignal.as_of_block.between(from_block, to_block),
        )
    ).all()
    grouped: dict[tuple[int, int], set[str]] = {}
    for lifecycle_id, block, action in rows:
        grouped.setdefault((lifecycle_id, block), set()).add(action)
    return {key: StoredDecision(next(iter(actions)) if len(actions) == 1 else None) for key, actions in grouped.items()}


def simulate(
    prepared: Prepared,
    quotes: dict[tuple[int, int, str, int], StoredQuote],
    risk_free: Decimal | None = None,
    *,
    stored_quotes_only: bool = False,
    stored: dict[tuple[int, int], StoredDecision] | None = None,
) -> Simulation:
    """Walk decision points in bar-end order, and lifecycles by netuid inside each point.

    The first point that needs an unstored quote stops the walk and lists the requests.
    `stored_quotes_only` rejects that order with `no_quote` and continues.
    A stored signal is compared at the same lifecycle and block. It does not replace the replay.
    """
    window = prepared.window
    spec = prepared.spec
    sim = Simulation()
    ledger = sim.ledger
    ledger.deposit("capital", spec.capital_rao)
    adapter = BtssStrategyAdapter(prepared.strategy)
    lifecycles = window.lifecycle_ids()
    opened: dict[int, tuple[int, int]] = {}
    peak: int | None = None
    if window.points:
        sim.equity.append((window.points[0], spec.capital_rao, spec.capital_rao))
    for point in window.points:
        spots = {lifecycle_id: window.spot(lifecycle_id, point.block_number) for lifecycle_id in lifecycles}
        equity = ledger.equity_tao_rao(spots)
        peak = equity if peak is None or (equity is not None and equity > peak) else peak
        missing: list[QuoteRequest] = []
        for lifecycle_id in lifecycles:
            holdings = {key: ledger.alpha_balance(key) for key in lifecycles if ledger.alpha_balance(key) > 0}
            context = window.context(lifecycle_id, point, prepared.config_hash, holdings)
            if context is None:
                sim.tallies["no_pool_row"] += 1
                continue
            blocked = ineligibility(prepared.strategy, context)  # type: ignore[arg-type]
            if blocked is not None:
                sim.tallies[f"BLOCKED:{blocked}"] += 1
                _compare(sim, lifecycle_id, point.block_number, "BLOCKED", stored)
                continue
            intent = adapter.on_event(context)[0]
            _compare(sim, lifecycle_id, point.block_number, intent.action, stored)
            reason = intent.explanation[0] if intent.explanation else ""
            if intent.action not in {"BUY", "SELL", "REDUCE"}:
                sim.tallies[f"{intent.action}:{reason}"] += 1
                continue
            record = OrderRecord(
                ref=f"{intent.signal_id}:{point.block_number}",
                signal_id=intent.signal_id,
                lifecycle_id=lifecycle_id,
                netuid=window.lifecycles[lifecycle_id].netuid,
                point=point,
                action=intent.action,
                size_rao=None,
                status="rejected",
                reason=None,
                explanation=",".join(intent.explanation),
            )
            if missing:
                request = _request(record, spec, ledger)
                if request is not None and _key(request) not in quotes:
                    missing.append(request)
                continue
            need = _execute(record, sim, window, quotes, prepared.policy, equity, peak, opened, stored_quotes_only=stored_quotes_only)
            if need is not None:
                missing.append(need)
                continue
            sim.orders.append(record)
        if missing:
            sim.missing = tuple(dict.fromkeys(missing))
            return sim
        sim.equity.append((point, ledger.equity_tao_rao(spots), ledger.tao_balance()))
    if window.points:
        last = window.points[-1]
        missing = []
        for lifecycle_id in lifecycles:
            if ledger.alpha_balance(lifecycle_id) <= 0:
                continue
            record = OrderRecord(
                ref=f"close:{lifecycle_id}:{last.block_number}",
                signal_id=f"close:{lifecycle_id}:{last.block_number}",
                lifecycle_id=lifecycle_id,
                netuid=window.lifecycles[lifecycle_id].netuid,
                point=last,
                action="SELL",
                size_rao=None,
                status="rejected",
                reason=None,
                explanation="end_of_run",
            )
            need = _execute(record, sim, window, quotes, prepared.policy, None, None, opened, stored_quotes_only=stored_quotes_only)
            if need is not None:
                missing.append(need)
                continue
            sim.orders.append(record)
            if record.status != "filled":
                sim.warnings.append(("position_marked_at_spot", f"lifecycle {lifecycle_id}: close rejected ({record.reason}); valued at spot"))
        if missing:
            sim.missing = tuple(missing)
            return sim
        spots = {lifecycle_id: window.spot(lifecycle_id, last.block_number) for lifecycle_id in lifecycles}
        final = ledger.equity_tao_rao(spots)
        if any(order.explanation == "end_of_run" for order in sim.orders):
            sim.equity.append((last, final, ledger.tao_balance()))
        sim.final_value_rao = final
    if stored:
        clock = {point.block_number for point in window.points}
        off = sorted({block for _lifecycle, block in stored if block not in clock})
        if off:
            shown = ", ".join(str(block) for block in off[:8])
            extra = "" if len(off) <= 8 else f" and {len(off) - 8} more"
            sim.warnings.append(("signal_off_clock", f"stored signals at {shown}{extra} are not 5-minute decision points"))
    if sim.tallies["no_stored_signal"]:
        count = sim.tallies["no_stored_signal"]
        sim.warnings.append(("no_stored_signal", f"{count} decisions had no stored signal at that block"))
    ledger.reconcile()
    points = tuple(EquityPoint(point.block_number, value) for point, value, _cash in sim.equity)
    filled = [order.fill for order in sim.orders if order.fill is not None and order.status == "filled"]
    sim.performance = measure(
        points,
        tuple(sim.closed),
        rejected_orders=sum(1 for order in sim.orders if order.status == "rejected"),
        traded_tao_rao=sum(fill.tao_rao or 0 for fill in filled) if filled else None,
        exposed_blocks=_exposed_blocks(sim.closed, opened, window),
        risk_free_per_period=risk_free,
        blocks_per_year=None,
    )
    return sim


def _request(record: OrderRecord, spec: RunSpec, ledger: Ledger) -> QuoteRequest | None:
    if record.action == "BUY":
        return QuoteRequest(record.lifecycle_id, record.netuid, record.point.block_number, "tao_to_alpha", spec.order_size_rao)
    held = ledger.alpha_balance(record.lifecycle_id)
    if record.action == "SELL" and held > 0:
        return QuoteRequest(record.lifecycle_id, record.netuid, record.point.block_number, "alpha_to_tao", held)
    return None


def _compare(
    sim: Simulation,
    lifecycle_id: int,
    block: int,
    action: str,
    stored: dict[tuple[int, int], StoredDecision] | None,
) -> None:
    if stored is None:
        return
    row = stored.get((lifecycle_id, block))
    if row is None:
        sim.tallies["no_stored_signal"] += 1
        return
    if row.action is None:
        sim.warnings.append(("ambiguous_stored_signal", f"lifecycle {lifecycle_id} block {block}: more than one stored action"))
        return
    if row.action != action:
        sim.warnings.append(("signal_disagreement", f"lifecycle {lifecycle_id} block {block}: stored {row.action}, replay {action}"))
        return
    sim.tallies["signal_match"] += 1


def _execute(
    record: OrderRecord,
    sim: Simulation,
    window: Window,
    quotes: dict[tuple[int, int, str, int], StoredQuote],
    policy: RiskPolicy,
    equity: int | None,
    peak: int | None,
    opened: dict[int, tuple[int, int]],
    *,
    stored_quotes_only: bool = False,
) -> QuoteRequest | None:
    """Fill or reject one order. Returns the request when its quote is not stored yet."""
    ledger = sim.ledger
    spec = window.spec
    block = window.blocks[record.point.block_number]
    pool = window.pool(record.lifecycle_id, block.block_number)
    spot = window.spot(record.lifecycle_id, block.block_number)
    lifecycle = window.lifecycles[record.lifecycle_id]
    if record.action == "REDUCE":
        record.reason = "reduce_not_sized"
        return None
    if record.action == "SELL":
        held = ledger.alpha_balance(record.lifecycle_id)
        if held <= 0:
            record.reason = "no_position"
            return None
        record.size_rao = held
    else:
        record.size_rao = spec.order_size_rao
        if spec.order_size_rao > ledger.tao_balance():
            record.reason = "insufficient_tao"
            return None
    request = _request(record, spec, ledger)
    assert request is not None
    quote = quotes.get(_key(request))
    if quote is None and not stored_quotes_only:
        return request
    fill = settle_quote(
        request,
        quote,
        market_kind=lifecycle.market_kind,
        spec_version=block.spec_version,
        fee_rate=None if pool is None else pool.fee_rate,
        spot_rao=spot,
    )
    record.fill = fill
    if fill.status != "filled":
        record.reason = fill.reason
        return None
    assert fill.tao_rao is not None and fill.alpha_rao is not None and fill.fee_rao is not None
    if fill.fee_check == "mismatch":
        sim.warnings.append(("fee_identity_mismatch", f"lifecycle {record.lifecycle_id} block {block.block_number}: runtime fee {fill.fee_rao}"))
    if record.action == "BUY":
        decision = check_order(
            RiskOrder(
                "buy",
                record.lifecycle_id,
                gross_tao_rao=fill.tao_rao,
                alpha_out_rao=fill.alpha_rao,
                fee_rate=None if pool is None else pool.fee_rate,
                tao_reserve_rao=None if pool is None or pool.tao_reserve_rao is None else int(pool.tao_reserve_rao),
                spot_rao=spot,
                equity_tao_rao=equity,
                peak_equity_tao_rao=peak,
            ),
            ledger,
            policy,
        )
        if not decision.allowed:
            record.reason = decision.reason
            return None
        ledger.post_buy(record.ref, record.lifecycle_id, fill.tao_rao, fill.alpha_rao)
        first, fees = opened.get(record.lifecycle_id, (block.block_number, 0))
        opened[record.lifecycle_id] = (first, fees + fill.fee_rao)
    else:
        before = ledger.realized_tao_rao
        ledger.post_sell(record.ref, record.lifecycle_id, fill.alpha_rao, fill.tao_rao)
        pnl = ledger.realized_tao_rao - before
        first, fees = opened.pop(record.lifecycle_id, (block.block_number, 0))
        sell_fee = None if spot is None else (fill.fee_rao * spot) // RAO_PER_TAO
        sim.closed.append(
            ClosedTrade(
                record.lifecycle_id,
                pnl,
                fee_tao_rao=None if sell_fee is None else fees + sell_fee,
                hold_blocks=block.block_number - first,
            )
        )
        sim.realized[record.lifecycle_id] = sim.realized.get(record.lifecycle_id, 0) + pnl
    record.status = "filled"
    record.reason = None
    return None


def _exposed_blocks(closed: list[ClosedTrade], opened: dict[int, tuple[int, int]], window: Window) -> int | None:
    """Blocks from each fill's open to its close. An open position runs to the last decision."""
    if not window.points:
        return None
    exposed = sum(trade.hold_blocks or 0 for trade in closed)
    last = window.points[-1].block_number
    for first, _fees in opened.values():
        exposed += last - first
    return exposed


def _key(request: QuoteRequest) -> tuple[int, int, str, int]:
    return (request.lifecycle_id, request.block_number, request.direction, request.size_rao)


def quotes_for(session: Session, prepared: Prepared) -> dict[tuple[int, int, str, int], StoredQuote]:
    spec = prepared.spec
    return stored_quotes(session, prepared.window.lifecycle_ids(), spec.from_block, spec.to_block)


def fail(session: Session, run: BacktestRun, prepared: Prepared, codes: tuple[str, ...] | list[str], *, now: datetime, detail: str | None = None) -> None:
    """Record why the run cannot produce a result. No fill and no metric is stored."""
    run.status = "failed"
    run.completed_at = now
    run.error = ", ".join(codes) if codes else (detail or "failed")
    for code in codes:
        session.add(BacktestWarning(run_id=run.id, code=code, detail=detail or _explain(code)))
    if not codes and detail:
        session.add(BacktestWarning(run_id=run.id, code="failed", detail=detail))
    _manifest(session, run, prepared)
    session.flush()


def persist(session: Session, run: BacktestRun, prepared: Prepared, sim: Simulation, *, now: datetime) -> None:
    """Store a completed simulation: orders, fills, ledger legs, positions, equity, metrics, and warnings."""
    assert not sim.missing and sim.performance is not None
    spec = prepared.spec
    session.add(
        BacktestStrategyVersion(
            run_id=run.id,
            strategy_id=spec.strategy,
            version=prepared.strategy.version,  # type: ignore[attr-defined]
            parameter_snapshot={"config": dict(spec.config), "config_hash": prepared.config_hash, "settings": prepared.snapshot},
        )
    )
    _manifest(session, run, prepared, tallies=dict(sim.tallies))
    order_ids: dict[str, int] = {}
    for record in sim.orders:
        row = BacktestOrder(
            run_id=run.id,
            signal_id=record.signal_id,
            lifecycle_id=record.lifecycle_id,
            netuid=record.netuid,
            as_of_block=record.point.block_number,
            as_of=record.point.block_time,
            action=record.action,
            requested_size_rao=None if record.size_rao is None else Decimal(record.size_rao),
            status=record.status,
            rejection_reason=record.reason if record.status == "rejected" else None,
            explanation=record.explanation,
        )
        session.add(row)
        session.flush()
        order_ids[record.ref] = row.id
        fill = record.fill
        if fill is not None and fill.status == "filled":
            session.add(
                BacktestFill(
                    order_id=row.id,
                    quantity_rao=Decimal(fill.alpha_rao or 0),
                    price_rao=None if fill.price_rao is None else Decimal(fill.price_rao),
                    fee_rao=Decimal(fill.fee_rao or 0),
                    fee_asset=fill.fee_asset,
                    quality="runtime_quote",
                    pool_block=fill.quote_block,
                    tao_rao=Decimal(fill.tao_rao or 0),
                    quote_block=fill.quote_block,
                    quote_direction=fill.direction,
                    quote_size_rao=Decimal(fill.size_rao),
                    spot_rao=None if fill.spot_rao is None else Decimal(fill.spot_rao),
                    cost_vs_spot_rao=None if fill.cost_vs_spot_rao is None else Decimal(fill.cost_vs_spot_rao),
                    model_version=fill.model_version,
                )
            )
    for leg in sim.ledger.legs:
        session.add(
            BacktestLedgerEntry(
                run_id=run.id,
                order_id=order_ids.get(leg.ref),
                asset=leg.asset if leg.lifecycle_id is None else f"ALPHA:{leg.lifecycle_id}",
                debit_rao=None if leg.debit_rao is None else Decimal(leg.debit_rao),
                credit_rao=None if leg.credit_rao is None else Decimal(leg.credit_rao),
                event_ref=leg.ref,
            )
        )
    for lifecycle_id in prepared.window.lifecycle_ids():
        held = sim.ledger.alpha_balance(lifecycle_id)
        traded = any(order.lifecycle_id == lifecycle_id and order.status == "filled" for order in sim.orders)
        if not traded:
            continue
        last = prepared.window.points[-1].block_number
        session.add(
            BacktestPosition(
                run_id=run.id,
                lifecycle_id=lifecycle_id,
                quantity_rao=Decimal(held),
                realized_pnl_rao=Decimal(sim.realized.get(lifecycle_id, 0)),
                unrealized_pnl_rao=_decimal(sim.ledger.unrealized_tao_rao(lifecycle_id, prepared.window.spot(lifecycle_id, last))),
            )
        )
    for point, value, cash in sim.equity:
        session.add(
            BacktestEquityPoint(
                run_id=run.id,
                as_of=point.block_time,
                block_number=point.block_number,
                tao_equity_rao=_decimal(value),
                cash_tao_rao=Decimal(cash),
                usd_equity=None,
            )
        )
    for name, value in _metrics(sim.performance):
        session.add(BacktestMetric(run_id=run.id, name=name, definition_version=METRICS_VERSION, value=value, applicable=value is not None))
    for code, detail in sim.warnings:
        session.add(BacktestWarning(run_id=run.id, code=code, detail=detail))
    if sim.performance.sharpe is None:
        session.add(BacktestWarning(run_id=run.id, code="sharpe_not_computed", detail="btbs.risk_free_per_period is not set, so Sharpe and Sortino stay empty"))
    if not any(order.status == "filled" for order in sim.orders):
        session.add(BacktestWarning(run_id=run.id, code="no_fills", detail="the strategy produced no filled order in this range"))
    run.status = "completed"
    run.completed_at = now
    run.final_value_rao = _decimal(sim.final_value_rao)
    run.net_pnl_rao = _decimal(sim.performance.net_pnl_tao_rao)
    run.total_return = sim.performance.total_return
    session.flush()


def _manifest(session: Session, run: BacktestRun, prepared: Prepared, tallies: dict | None = None) -> None:
    window = prepared.window
    coverage = dict(window.coverage)
    coverage["codes"] = list(window.codes)
    if tallies is not None:
        coverage["decisions"] = tallies
    session.add(
        BacktestDataManifest(
            run_id=run.id,
            source="btis",
            dataset_version=DATASET_VERSION,
            coverage=coverage,
            start_block=prepared.spec.from_block,
            end_block=prepared.spec.to_block,
            checksum=window.checksum,
        )
    )


def _metrics(performance: Performance) -> list[tuple[str, Decimal | None]]:
    rows: list[tuple[str, Decimal | None]] = []
    for item in fields(performance):
        value = getattr(performance, item.name)
        if isinstance(value, dict):
            continue
        rows.append((item.name, None if value is None else Decimal(value)))
    return rows


def _decimal(value: int | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _rao(value: Decimal | None) -> int | None:
    return None if value is None else int(value * RAO_PER_TAO)


EXPLANATIONS = {
    "beyond_ingestion": "to_block is above the live_blocks checkpoint",
    "no_ingestion_checkpoint": "no live_blocks checkpoint is stored",
    "range_not_stored": "the first or last block of the range is not stored",
    "missing_block": "the range has a gap in stored blocks",
    "unsupported_spec": "a block in the range has a spec with no seeded parser and no stored COMPATIBLE decoder",
    "missing_spot": "a pool row in the range has no spot price",
    "missing_fee": "a pool row in the range has no fee rate",
    "missing_reserve": "a pool row in the range has no reserve",
    "missing_pool": "no pool rows are stored for the selected subnets in the range",
    "no_decision_points": "no bar of the configured interval closes inside the range",
    "reversed_range": "from_block is above to_block",
    "no_strategy_checkpoint": "btss_registry has no checkpoint, so this run has no strategy watermark",
}


def _explain(code: str) -> str:
    base = code.split(":", 1)[0]
    if base == "no_lifecycle":
        return f"netuid {code.split(':', 1)[1]} has no lifecycle covering the whole range"
    if base == "root_not_amm":
        return f"netuid {code.split(':', 1)[1]} is root, which is not an AMM market"
    return EXPLANATIONS.get(code, code)
