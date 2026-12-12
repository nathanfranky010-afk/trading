"""Historical paper statements from one account's recorded journal, never its current mutable balance."""

from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction

from sqlalchemy import and_, exists, select

from app.analytics.correlation import REGIME_VERSION
from app.analytics.liquidity import MODEL_VERSION, usable_output
from app.analytics.pipeline import HEALTH_PREFIX, REGIMES
from app.backtesting.accounting.ledger import Ledger
from app.core.errors import ConfigError
from app.database.models import Block, LiquidityEstimate, MarketRegime, SubnetLifecycle, SystemHealth
from app.database.models.base import whole_rao as whole
from app.database.models.btps import PaperAccount, PaperAttempt, PaperEntry, PaperFill, PaperOrder, PaperReservation, PaperWorker
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import StrategyRun, StrategySignal, StrategyVersion
from app.monitoring.daily_data import finalized_head, live_sample, reading
from app.monitoring.health import CHECKPOINT_STALL
from app.paper.account import OPENING, _apply
from app.paper.policy import stored_policy

PAPER_METRICS = (
    "orders", "buy_attempts", "sell_attempts", "buy_fills", "sell_fills", "rejected_orders", "cooldown_blocks",
    "same_block_reentries", "delayed_reentries", "cooldown_fill_violations", "initial_capital_rao", "protected_reserve_rao",
    "cash_rao", "reserved_buy_cash_rao", "available_cash_rao", "open_positions", "equity_rao", "realized_pnl_rao",
    "unrealized_pnl_rao", "net_pnl_rao", "period_net_pnl_rao", "observed_drawdown_rao", "largest_subnet_bps",
    "turnover_rao", "turnover_bps", "round_trips", "closed_net_pnl_rao",
)


def _signal_at(signal_id, when):
    recorded = exists().where(StrategyRun.id == StrategySignal.run_id, StrategyRun.evaluated_at <= when)
    return and_(StrategySignal.signal_id == signal_id, StrategySignal.as_of <= when,
                recorded.correlate(StrategySignal, when.class_))


def _journal(session, account_id, end):
    return session.execute(select(
        PaperEntry, SubnetLifecycle.netuid, PaperOrder.id.label("order_id"), PaperFill.block_number,
        StrategyVersion.strategy_id, StrategyVersion.version,
    ).outerjoin(SubnetLifecycle, SubnetLifecycle.id == PaperEntry.lifecycle_id).outerjoin(PaperOrder, and_(
        PaperOrder.account_id == PaperEntry.account_id, PaperOrder.order_key == PaperEntry.ref, PaperOrder.created_at < end,
    )).outerjoin(PaperFill, PaperFill.order_id == PaperOrder.id).outerjoin(
        StrategySignal, _signal_at(PaperOrder.signal_id, PaperEntry.created_at),
    ).outerjoin(StrategyVersion, and_(StrategyVersion.id == StrategySignal.version_id,
                                     StrategyVersion.created_at <= PaperEntry.created_at)).where(
        PaperEntry.account_id == account_id, PaperEntry.created_at < end,
    ).order_by(PaperEntry.id)).all()


def _entry_regime(session, lifecycle, block, observed_at):
    if block is None:
        return None, None
    # Regime rows are insert-once but lack a write timestamp. Require the publisher's
    # timestamped coverage as well as a label at or behind the opening fill's block.
    coverage = select(SystemHealth.committed_height).where(
        SystemHealth.process == HEALTH_PREFIX + REGIMES, SystemHealth.sampled_at <= observed_at,
        SystemHealth.last_error.is_(None), SystemHealth.committed_height.is_not(None),
    ).order_by(SystemHealth.sampled_at.desc()).limit(1).scalar_subquery()
    row = session.execute(select(MarketRegime.id, MarketRegime.label).where(
        MarketRegime.scope == "subnet", MarketRegime.lifecycle_id == lifecycle, MarketRegime.model_version == REGIME_VERSION,
        MarketRegime.as_of_block <= block, MarketRegime.as_of_block <= coverage,
    ).order_by(MarketRegime.as_of_block.desc()).limit(1)).first()
    return (row.label, row.id) if row else (None, None)


@dataclass
class Book:
    ledger: Ledger = field(default_factory=Ledger)
    contributed: int = 0
    held: dict = field(default_factory=dict)
    active_cycles: dict = field(default_factory=dict)
    closed: list = field(default_factory=list)
    opening_seen: bool = False
    turnover: int = 0
    flat_peak_net: int = 0

    def append(self, row, initial, start):
        entry = row.PaperEntry
        tao, alpha = whole(entry.tao_rao), whole(entry.alpha_rao)
        if tao is None or (entry.kind in {"buy", "sell"} and alpha is None):
            raise ValueError("invalid ledger amount")
        if not self.opening_seen:
            if (entry.ref, entry.kind, tao) != (OPENING, "deposit", initial):
                raise ValueError("opening deposit missing or inconsistent")
            self.opening_seen = True
        _apply(self.ledger, entry.ref, entry.kind, entry.lifecycle_id, tao, alpha)
        if entry.kind in {"deposit", "withdraw"}:
            self.contributed += tao if entry.kind == "deposit" else -tao
            return
        life = entry.lifecycle_id
        if entry.created_at >= start:
            self.turnover += tao
        if life not in self.held:
            self.active_cycles[life] = {
                "netuid": row.netuid, "lifecycle_id": life, "opened_at": entry.created_at,
                "open_block": row.block_number, "entry_strategy": row.strategy_id, "entry_version": row.version,
                "net_pnl_rao": 0, "entry_ids": [],
            }
        cycle = self.active_cycles[life]
        cycle["entry_ids"].append(entry.id)
        cycle["net_pnl_rao"] += tao if entry.kind == "sell" else -tao
        amount = self.ledger.alpha_balance(life)
        if amount:
            self.held[life] = amount
        else:
            del self.held[life]
            self.active_cycles.pop(life)
            if entry.created_at >= start:
                cycle.update(closed_at=entry.created_at, close_block=row.block_number)
                self.closed.append(cycle)
        if not self.held:
            self.flat_peak_net = max(self.flat_peak_net, self.ledger.tao_balance() - self.contributed)


def _liquidation(session, generation, key, head, block, end):
    if head is None:
        return None, None, "no_fresh_finalized_head"
    if block is None or block.inserted_at >= end or not end - CHECKPOINT_STALL <= block.block_time < end:
        return None, None, "missing_or_stale_header"
    if (generation is None or max(generation.first_seen_block, generation.registered_at_block) > head
            or (generation.ended_block is not None and generation.ended_block <= head)):
        return None, None, "inactive_lifecycle"
    quote = session.get(LiquidityEstimate, key)
    # A later overwrite cannot be used to reconstruct the earlier value or even
    # its timestamp. Handle it exactly like a missing full-size quote.
    if quote is None or quote.quoted_at is None or quote.quoted_at >= end:
        return None, None, "no_dated_exact_size_quote"
    stamp = quote.quoted_at.isoformat()
    if quote.stale or quote.quoted_at < block.block_time:
        return None, stamp, "stale_quote"
    output = usable_output(quote)
    if output is None:
        if whole(quote.output_rao) is None or whole(quote.fee_rao) is None:
            return None, stamp, "invalid_output_or_fee"
        return None, stamp, "invalid_quote_cost"
    return output, stamp, None


def _valuation(session, book, end):
    cash = book.ledger.tao_balance()
    if not book.held:
        return cash, 0 if cash else None, []
    sample = live_sample(session, end)
    head = finalized_head(sample, end)
    block = session.get(Block, head) if head is not None else None
    marks = []
    subnet_values = defaultdict(int)
    for life, amount in sorted(book.held.items()):
        generation = session.get(SubnetLifecycle, life)
        key = (life, head, "alpha_to_tao", amount, MODEL_VERSION)
        value, quoted_at, reason = _liquidation(session, generation, key, head, block, end)
        netuid = generation.netuid if generation is not None else None
        marks.append({
            "lifecycle_id": life, "netuid": netuid, "alpha_rao": amount, "net_tao_rao": value,
            "quote_key": list(key), "quoted_at": quoted_at, "withheld_reason": reason,
            "head_sample_at": sample.sampled_at.isoformat() if sample else None,
        })
        if value is not None:
            subnet_values[netuid] += value
    if any(mark["net_tao_rao"] is None for mark in marks):
        return None, None, marks
    equity = cash + sum(subnet_values.values())
    return equity, max(subnet_values.values()) * 10_000 // equity if equity else None, marks


def _protected(session, account, end):
    worker = session.get(PaperWorker, account.id)
    if worker is not None and worker.updated_at < end:
        row = worker
        source = f"btps.paper_workers({account.id},updated_at={worker.updated_at.isoformat()})"
    else:
        decision = session.execute(select(RiskPolicy, RiskDecision.id).join(
            RiskDecision, RiskDecision.policy_id == RiskPolicy.id,
        ).where(RiskDecision.paper_account_id == account.id, RiskDecision.created_at < end,
                RiskDecision.evaluated_at < end, RiskPolicy.created_at < end
        ).order_by(RiskDecision.created_at.desc(), RiskDecision.id.desc()).limit(1)).first()
        row = decision.RiskPolicy if decision else None
        source = f"last recorded btrs.risk_decisions({decision.id if decision else None}) joined to risk_policies"
    if row is None or row.capital_policy is None:
        return reading(None, source)
    try:
        policy = stored_policy(row)
        if isinstance(row, RiskPolicy) and row.version != policy.version:
            return reading(None, source)
    except ConfigError:
        return reading(None, source)
    initial = whole(account.initial_tao_rao)
    fraction = Fraction(policy.capital.reserve_fraction)
    return reading(None if initial is None else int(fraction * initial), f"{source}; {policy.version} × paper_accounts.initial_tao_rao")


def _reserved(session, account_id, end):
    rows = session.execute(select(PaperReservation, RiskDecision.created_at, RiskDecision.action,
                                  PaperOrder.created_at.label("order_at"), PaperOrder.action, PaperOrder.status, PaperFill.id)
        .outerjoin(RiskDecision, and_(RiskDecision.decision_id == PaperReservation.decision_id,
                                     RiskDecision.paper_account_id == account_id, RiskDecision.signal_id == PaperReservation.signal_id))
        .outerjoin(PaperOrder, and_(PaperOrder.account_id == account_id, PaperOrder.order_key == PaperReservation.decision_id,
                                    PaperOrder.signal_id == PaperReservation.signal_id))
        .outerjoin(PaperFill, PaperFill.order_id == PaperOrder.id)
        .where(PaperReservation.account_id == account_id))
    reserved = 0
    for reservation, decision_at, decision_side, order_at, order_side, status, fill_id in rows:
        if order_at is None and decision_at is None:
            return None
        decision_known = decision_at is not None and decision_at < end
        order_known = order_at is not None and order_at < end
        if not order_known and not decision_known:
            continue  # first dated evidence is after the cutoff
        order_side = order_side if order_known else None
        decision_side = decision_side if decision_known else None
        if decision_side and order_side and decision_side != order_side:
            return None
        side = order_side or decision_side
        if side in {"SELL", "REDUCE"}:
            continue  # these holds are denominated in alpha
        if side != "BUY" or not order_known:
            return None  # approval alone is not a timestamped record of the hold
        if status == "filled" and fill_id is not None:
            continue
        if status != "reserved":
            return None
        if reservation.released_at is not None and reservation.released_at < end:
            # released_at is the effective signal time, not the write time. Never backdate
            # an uncorroborated release to make cash look available at yesterday's close.
            return None
        amount = whole(reservation.permitted_rao)
        if amount is None:
            return None
        reserved += amount
    return reserved


def _attribution(session, cycles):
    groups = {dimension: {} for dimension in ("netuid", "entry_strategy", "holding_blocks", "entry_regime")}
    for cycle in cycles:
        opened, closed = cycle["open_block"], cycle["close_block"]
        duration = closed - opened if opened is not None and closed is not None and closed >= opened else None
        cycle["holding_blocks"] = duration
        cycle["entry_regime"], cycle["regime_row_id"] = _entry_regime(session, cycle["lifecycle_id"], opened, cycle["opened_at"])
        cycle["opened_at"] = cycle["opened_at"].isoformat()
        cycle["closed_at"] = cycle["closed_at"].isoformat()
        for dimension, buckets in groups.items():
            label = cycle[dimension]
            if dimension == "entry_strategy" and label is not None:
                label = f"{label}@{cycle['entry_version']}"
            key = "unknown" if label is None else str(label)
            bucket = buckets.setdefault(key, {"round_trips": 0, "net_pnl_rao": 0})
            bucket["round_trips"] += 1
            bucket["net_pnl_rao"] += cycle["net_pnl_rao"]
    return {"closed_cycles": cycles, "by": groups}


def _actions(session, account_id, start, end, entries, cooldown):
    orders = session.execute(select(PaperOrder, PaperFill.id, StrategySignal.netuid, StrategySignal.lifecycle_id,
                                    StrategySignal.as_of_block).outerjoin(PaperFill, PaperFill.order_id == PaperOrder.id)
        .outerjoin(StrategySignal, _signal_at(PaperOrder.signal_id, PaperOrder.created_at))
        .where(PaperOrder.account_id == account_id, PaperOrder.created_at >= start, PaperOrder.created_at < end)).all()
    # An order is a persisted evaluation. Count worker-only attempts once, not again for the same order.
    unrepresented = ~exists().where(PaperOrder.account_id == account_id, PaperOrder.signal_id == PaperAttempt.signal_id,
                                    PaperOrder.created_at < end, PaperOrder.created_at >= start)
    attempts = session.execute(select(PaperAttempt, StrategySignal.action, StrategySignal.netuid, StrategySignal.lifecycle_id)
        .outerjoin(StrategySignal, _signal_at(PaperAttempt.signal_id, PaperAttempt.created_at))
        .where(PaperAttempt.account_id == account_id, PaperAttempt.created_at >= start,
               PaperAttempt.created_at < end, unrepresented)).all()
    all_actions = [o.action for o, *_ in orders] + [r.action for r in attempts]
    order_source = "btps.paper_orders(account_id,created_at in period); paper_fills.order_id"
    action_source = order_source + "; plus paper_attempts with no same-period order for that account/signal"
    metrics = {
        "orders": reading(len(orders), order_source),
        "buy_attempts": reading(all_actions.count("BUY") if None not in all_actions else None, action_source),
        "sell_attempts": reading(sum(a in {"SELL", "REDUCE"} for a in all_actions) if None not in all_actions else None, action_source),
        "buy_fills": reading(sum(o.action == "BUY" and fill is not None for o, fill, *_ in orders), order_source),
        "sell_fills": reading(sum(o.action in {"SELL", "REDUCE"} and fill is not None for o, fill, *_ in orders), order_source),
        "rejected_orders": reading(sum(o.status == "rejected" for o, *_ in orders), order_source),
        "cooldown_blocks": reading(sum(o.reason == "reentry_cooldown" for o, *_ in orders), order_source),
    }
    timeline = []
    for row in entries:
        e = row.PaperEntry
        if e.kind in {"buy", "sell"}:
            timeline.append((e.created_at, row.order_id or 0, 1, e.id, "trade", row))
    for o, fill, subnet, life, block in orders:
        if o.action == "BUY":
            timeline.append((o.created_at, o.id, 0, o.id, "order", (subnet, life, block, fill)))
    for a, side, subnet, life in attempts:
        if side == "BUY":
            timeline.append((a.created_at, 0, 0, a.id, "attempt", (subnet, life, a.block_number, None)))
    balances, exits, reentries = defaultdict(int), {}, []
    journal_orders = {row.order_id for row in entries}
    incomplete = None in all_actions or any(
        o.action == "BUY" and o.status == "filled" and (fill is None or o.id not in journal_orders) for o, fill, *_ in orders
    )
    ambiguous = {(r.PaperEntry.created_at, r.netuid) for r in entries if r.PaperEntry.kind in {"buy", "sell"}}
    for stamp, _, _, key, kind, row in sorted(timeline, key=lambda item: item[:4]):
        if kind == "trade":
            entry = row.PaperEntry
            amount = whole(entry.alpha_rao)
            if amount is None:
                incomplete = True
                continue
            balances[entry.lifecycle_id] += amount if entry.kind == "buy" else -amount
            if entry.kind == "sell" and balances[entry.lifecycle_id] == 0:
                previous = exits.get(row.netuid)
                if (previous is None or row.block_number is None or previous[0] is None
                        or row.block_number >= previous[0]):
                    exits[row.netuid] = (row.block_number, entry.id)
            continue
        subnet, life, block, fill = row
        if subnet is None or block is None or (kind == "attempt" and (stamp, subnet) in ambiguous):
            incomplete = True
            continue
        if balances[life] or subnet not in exits:
            continue
        exited, entry_id = exits[subnet]
        if exited is None:
            incomplete = True
            continue
        gap = block - exited
        reentries.append({"source": f"btps.paper_{kind}s:{key}", "exit_entry_id": entry_id, "netuid": subnet,
                          "gap_blocks": gap, "fill_id": fill,
                          "violated": fill is not None and (gap <= 0 or gap < cooldown)})
    for name, count in (
        ("same_block_reentries", sum(r["gap_blocks"] == 0 for r in reentries)),
        ("delayed_reentries", sum(r["gap_blocks"] > 0 for r in reentries)),
        ("cooldown_fill_violations", sum(r["violated"] for r in reentries)),
    ):
        metrics[name] = reading(None if incomplete else count, action_source + "; see reentries and journal by netuid")
    return metrics, reentries


def account_period(session, account_id, start, end, cooldown):
    account = session.get(PaperAccount, account_id)
    if account is None or max(account.opened_at, account.created_at) >= end:
        source = f"btps.paper_accounts({account_id},created_at and opened_at < end): none"
        return {"status": "account_not_observed", "metrics": {k: reading(None, source) for k in PAPER_METRICS}, "account_id": account_id}
    initial = whole(account.initial_tao_rao)
    entries = _journal(session, account_id, end)
    metrics, reentries = _actions(session, account_id, start, end, entries, cooldown)
    result = {"status": "ok", "account_id": account_id, "mode": account.mode, "metrics": metrics, "reentries": reentries}
    journal = f"btps.paper_entries(account_id={account_id},created_at < end,order by id)"
    metrics["initial_capital_rao"] = reading(initial, f"btps.paper_accounts({account_id}).initial_tao_rao")
    metrics["protected_reserve_rao"] = _protected(session, account, end)
    book = Book()
    try:
        for row in entries:
            if row.PaperEntry.created_at < start:
                book.append(row, initial, start)
        start_equity, _, opening_marks = _valuation(session, book, start)
        opening_net = start_equity - book.contributed if start_equity is not None else None
        if not book.opening_seen and account.created_at < start:
            raise ValueError("missing opening")
        for row in entries:
            if row.PaperEntry.created_at >= start:
                book.append(row, initial, start)
        if not book.opening_seen:
            raise ValueError("missing opening")
    except (ConfigError, ValueError):
        result["status"] = "incomplete_journal"
        result["reentries"] = []
        for name in ("same_block_reentries", "delayed_reentries", "cooldown_fill_violations"):
            metrics[name] = reading(None, journal + "; inconsistent journal")
        for name in PAPER_METRICS:
            metrics.setdefault(name, reading(None, journal + "; inconsistent journal"))
        return result
    equity, concentration, marks = _valuation(session, book, end)
    cash, realized = book.ledger.tao_balance(), book.ledger.realized_tao_rao
    net = None if equity is None else equity - book.contributed
    peak = max(book.flat_peak_net, opening_net if opening_net is not None else 0, net if net is not None else 0)
    reserved = _reserved(session, account_id, end)
    trips = book.closed
    opening_equity = initial if account.created_at >= start else start_equity
    receipts = journal + "; flat-to-flat cycles with closing created_at in period; see attribution.closed_cycles"
    valuation = journal + "; exact retained btis.liquidity_estimates and live head (see marks)"
    for name, value, source in (
        ("cash_rao", cash, journal), ("reserved_buy_cash_rao", reserved, "btps.paper_reservations; account-scoped btrs.risk_decisions; dated btps.paper_orders and paper_fills"),
        ("available_cash_rao", cash - reserved if reserved is not None else None, "cash_rao - reserved_buy_cash_rao"),
        ("open_positions", len(book.held), journal), ("equity_rao", equity, valuation),
        ("realized_pnl_rao", realized, journal), ("unrealized_pnl_rao", None if net is None else net - realized, valuation),
        ("net_pnl_rao", net, valuation + " minus net deposits"), ("period_net_pnl_rao", None if net is None or opening_net is None else net - opening_net, valuation + "; both boundary marks"),
        ("observed_drawdown_rao", None if net is None else peak - net, valuation + "; peak across opening capital, fully flat journal states and observed boundary marks"),
        ("largest_subnet_bps", concentration, valuation), ("turnover_rao", book.turnover, journal + "; sum of gross buy TAO and net sell TAO in period"),
        ("turnover_bps", book.turnover * 10_000 // opening_equity if opening_equity else None, "turnover_rao / opening equity (initial deposit for a new account)"),
        ("round_trips", len(trips), receipts), ("closed_net_pnl_rao", sum(trip["net_pnl_rao"] for trip in trips), receipts),
    ):
        metrics[name] = reading(value, source)
    result.update(opening_marks=opening_marks, marks=marks, attribution=_attribution(session, trips),
                  net_expectancy=None if not trips else {"net_pnl_rao": metrics["closed_net_pnl_rao"]["value"], "round_trips": len(trips)})
    return result
