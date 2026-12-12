"""Forward-only research books: decide on a sealed pin, try the fixed size at the next pin."""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from app.analytics.quant_archive import Archive
from app.analytics.quant_features import factor_rows
from app.application.score_publication import payload_checksum
from app.backtesting.accounting.ledger import Ledger
from app.backtesting.adaptive_sizing import Choice, Pin, choose_size, outlook
from app.backtesting.metrics import ClosedTrade, EquityPoint, measure
from app.strategy.adaptive_portfolio import CASH, MOMENTUM, STRATEGY, PortfolioPolicy

REPLAY_VERSION = "btbs-adaptive-portfolio-v1"


@dataclass(frozen=True)
class Intent:
    decision_block: int
    due_block: int
    life: int
    side: str
    size: int
    reason: str
    forecast: Fraction | None = None

    def evidence(self):
        return {"decision_block": self.decision_block, "due_block": self.due_block, "lifecycle_id": self.life,
                "side": self.side, "input_rao": self.size, "reason": self.reason}


@dataclass
class Marks:
    quotes: dict
    failures: dict
    values: dict
    equity: int | None
    es: int | None


class ResearchBook:
    def __init__(self, arm, initial, *, delay_slots=1):
        if not isinstance(delay_slots, int) or delay_slots < 1:
            raise ValueError("execution delay must be at least one slot")
        self.arm = arm
        self.delay_slots = delay_slots
        self.ledger = Ledger()
        self.ledger.deposit("initial", initial)
        self.entry_cost: dict[int, int] = {}
        self.peak = initial
        self.observed_drawdown = 0
        self.halted = False
        self.pending: list[Intent] = []
        self.frames = []
        self.closed = []

    def schedule(self, pin, life, side, size, reason, forecast=None):
        block = pin.frame.block
        due = block + self.delay_slots * pin.frame.stride_blocks
        self.pending.append(Intent(block, due, life, side, size, reason, forecast))

    def mark(self, pin: Pin) -> Marks:
        quotes, failures, values = {}, {}, {}
        for life in self.entry_cost:
            quote, reason = pin.liquidation(life, self.ledger.alpha_balance(life))
            values[life] = quote.proceeds if quote else None
            if quote is None:
                failures[life] = reason
            else:
                quotes[life] = quote
        equity = es = None
        if not failures:
            equity = self.ledger.tao_balance() + sum(values.values())
            gross = {life: sell.proceeds + sell.extra_cost for life, sell in quotes.items()}
            es = pin.scenarios.portfolio_es(gross, pin.policy.es_confidence)
            self.peak = max(self.peak, equity)
            self.observed_drawdown = max(self.observed_drawdown, self.peak - equity)
            if self.peak - equity >= self.peak * Fraction(pin.policy.capital.max_drawdown_fraction):
                self.halted = True
        return Marks(quotes, failures, values, equity, es)

    def attempt(self, pin: Pin, intent: Intent) -> dict:
        audit = {**intent.evidence(), "observed_block": pin.frame.block, "status": "not_filled"}
        if pin.frame.block != intent.due_block:
            return {**audit, "refusal": "missing_scheduled_pin"}
        marks = self.mark(pin)
        ref = f"{self.arm}:{intent.decision_block}:{intent.side}:{intent.life}"
        if intent.side == "SELL":
            held = self.ledger.alpha_balance(intent.life)
            if held != intent.size or held == 0:
                return {**audit, "refusal": "position_changed"}
            sell = marks.quotes.get(intent.life)
            if sell is None:
                return {**audit, "refusal": marks.failures[intent.life]}
            self.ledger.post_sell(ref, intent.life, held, sell.proceeds)
            pnl = sell.proceeds - self.entry_cost.pop(intent.life)
            self.closed.append(ClosedTrade(intent.life, pnl))
            audit.update(receipt=sell.evidence(), cash_delta_rao=sell.proceeds, closed_net_pnl_rao=pnl)
        else:
            if self.halted:
                return {**audit, "refusal": "drawdown_halt"}
            choice, reason = choose_size(pin, self.arm, intent.life, self.ledger.tao_balance(), marks.values,
                                         self.peak, intent.forecast, fixed_size=intent.size)
            if choice is None:
                return {**audit, "refusal": reason}
            self.ledger.post_buy(ref, intent.life, choice.buy.debit, choice.buy.quote.output_rao)
            self.entry_cost[intent.life] = choice.buy.debit
            audit.update(receipt=choice.buy.evidence(), cash_delta_rao=-choice.buy.debit,
                         fill_risk_check=choice.evidence())
        return {**audit, "status": "simulated_fill", "cash_after_rao": self.ledger.tao_balance()}

    def alternative(self, pin, life, marks, eligible):
        """Compare with cash from selling THIS holding. Do not spend an unfilled sale."""
        if self.arm != STRATEGY or self.halted or marks.equity is None:
            return None
        funded = marks.values[life]
        other = {k: value for k, value in marks.values.items() if k != life}
        options = []
        for dest in eligible:
            choice, _ = choose_size(pin, STRATEGY, dest, self.ledger.tao_balance() + funded, other, self.peak,
                                    pin.readings[dest].gross_forecast, funded=funded)
            if choice is not None:
                options.append(choice)
        return max(options, key=lambda c: (c.risk_adjusted_gain, -c.life), default=None)

    def review_holding(self, pin, life, marks, eligible):
        held = self.ledger.alpha_balance(life)
        record = {"lifecycle_id": life, "held_alpha_rao": held, "entry_cash_debit_rao": self.entry_cost[life]}
        sell = marks.quotes.get(life)
        reading = pin.readings.get(life)
        if sell is None:
            return {**record, "action": "HOLD_UNPRICED", "reason": marks.failures[life],
                    "full_exit": None, "stressed_net_exit_rao": None,
                    "observed_deterioration": reading.deterioration if reading else None, "drawdown_halted": self.halted}
        policy = pin.policy
        stress = pin.exit_stress(life, sell)
        gross = sell.proceeds + sell.extra_cost
        held_es = pin.scenarios.portfolio_es({life: gross}, policy.es_confidence)
        hold = outlook(gross, reading.gross_forecast, 0, held_es, policy.risk_aversion)
        best = self.alternative(pin, life, marks, eligible)
        gain_over_hold = None if best is None or hold is None else best.risk_adjusted_gain - hold[1]
        evidence = list(reading.deterioration)
        if sell.impact > Fraction(policy.capital.max_price_impact) and "liquidity_contraction" not in evidence:
            evidence.append("exit_impact_deterioration")
        reasons = []
        if self.halted:
            reasons.append("drawdown_halt")
        if marks.es is not None and marks.es > marks.equity * Fraction(policy.max_es_fraction):
            reasons.append("portfolio_es_cap")
        cost = self.entry_cost[life]
        if cost - stress.proceeds >= cost * Fraction(policy.stop_fraction):
            reasons.append("stressed_full_position_stop")
        if self.arm == STRATEGY:
            if len(evidence) >= 2:
                reasons.append("corroborated_deterioration")
            nonprice = set(evidence) - {"negative_alpha_outlook", "adverse_regime_transition"}
            if nonprice and gain_over_hold is not None and gain_over_hold > 0:
                reasons.append("superior_funded_net_alternative")
        elif self.arm == MOMENTUM and reading.row.value("momentum_1") is not None and reading.row.value("momentum_1") < 0:
            reasons.append("momentum_reversal")
        if reasons:
            self.schedule(pin, life, "SELL", held, reasons[0])
        return {
            **record, "action": "SELL_NEXT_PIN" if reasons else "HOLD", "reasons": reasons, "deterioration": evidence,
            "full_exit": sell.evidence(), "net_exit_rao": sell.proceeds, "stressed_net_exit_rao": stress.proceeds,
            "stress_evidence": stress.evidence(),
            "hold_risk_adjusted_gain_rao": None if hold is None else hold[1],
            "funded_alternative": None if best is None else best.evidence(), "gain_over_hold_rao": gain_over_hold,
        }

    def plan(self, pin: Pin, marks: Marks):
        if self.arm == CASH:
            return [], []
        candidates, eligible = {}, []
        for life, reading in pin.readings.items():
            if life in self.entry_cost:
                continue
            reasons = reading.entry_reasons(self.arm, pin.policy)
            candidates[life] = {"lifecycle_id": life, "action": "ABSTAIN", "reasons": reasons}
            if not reasons:
                eligible.append(life)
        holdings = [self.review_holding(pin, life, marks, eligible) for life in sorted(self.entry_cost)]
        options: list[Choice] = []
        for life in eligible:
            if self.halted or self.pending:
                candidates[life]["reasons"] = ["drawdown_halt" if self.halted else "awaiting_exit"]
                continue
            choice, reason = choose_size(pin, self.arm, life, self.ledger.tao_balance(), marks.values, self.peak,
                                         pin.readings[life].gross_forecast)
            if choice is None:
                candidates[life]["reasons"] = [reason]
            else:
                options.append(choice)
                candidates[life].update(choice=choice.evidence(), reasons=["lower_rank"])
        if options:
            def rank(choice):
                if self.arm == MOMENTUM:
                    return pin.readings[choice.life].row.value("momentum_window"), -choice.life
                return choice.risk_adjusted_gain, -choice.life
            best = max(options, key=rank)
            self.schedule(pin, best.life, "BUY", best.buy.quote.size_rao, self.arm, pin.readings[best.life].gross_forecast)
            candidates[best.life].update(action="BUY_NEXT_PIN", reasons=["selected"])
        return holdings, list(candidates.values())

    def advance(self, pin: Pin):
        due = [order for order in self.pending if order.due_block <= pin.frame.block]
        self.pending = [order for order in self.pending if order.due_block > pin.frame.block]
        attempts = [self.attempt(pin, intent) for intent in due]
        marks = self.mark(pin)
        # While an earlier instruction is in flight, keep marking the book but do
        # not schedule a duplicate or spend cash from an unsettled exit.
        holdings, entries = ([], []) if self.pending else self.plan(pin, marks)
        self.frames.append({
            "block": pin.frame.block, "block_hash": pin.frame.block_hash, "decision_at": pin.frame.decision_at.isoformat(),
            "attempts": attempts, "cash_rao": self.ledger.tao_balance(), "positions_alpha_rao": {
                life: self.ledger.alpha_balance(life) for life in self.entry_cost},
            "liquidation_values_rao": marks.values, "equity_rao": marks.equity, "observed_peak_rao": self.peak,
            "portfolio_es_rao": marks.es, "drawdown_halted": self.halted, "holdings": holdings, "entries": entries,
        })

    def report(self, initial, gaps):
        self.ledger.reconcile()
        points = [EquityPoint(f["block"], f["equity_rao"]) for f in self.frames]
        complete = bool(points) and not gaps and all(p.equity_tao_rao is not None for p in points)
        perf = measure(tuple(points), tuple(self.closed))
        net = None if not points or points[-1].equity_tao_rao is None else points[-1].equity_tao_rao - initial
        fills = [a for f in self.frames for a in f["attempts"] if a["status"] == "simulated_fill"]
        realized = self.ledger.realized_tao_rao
        return {
            "frames": self.frames, "pending_at_end": [i.evidence() for i in self.pending],
            "summary": {"initial_cash_rao": initial, "simulated_fills": len(fills), "closed_trades": len(self.closed),
                        "realized_net_pnl_rao": realized, "terminal_net_pnl_rao": net,
                        "closed_trade_mean_net_rao_floor": None if not self.closed else realized // len(self.closed),
                        "max_drawdown_rao": self.observed_drawdown if complete else None,
                        "max_close_drawdown_rao": perf.max_drawdown_tao_rao if complete else None, "complete_mark_path": complete,
                        "traded_tao_rao": sum(a["receipt"]["input_rao"] if a["side"] == "BUY"
                                              else a["receipt"]["output_rao"] for a in fills),
                        "blocked_fills": sum(a["status"] == "not_filled" for f in self.frames for a in f["attempts"]),
                        "end_open_positions": len(self.entry_cost), "drawdown_halted": self.halted},
        }


def run_portfolio_study(archive: Archive, policy: PortfolioPolicy) -> dict:
    rows = factor_rows(archive)
    by_block = defaultdict(list)
    for block, life in rows:
        by_block[block].append(life)
    books = {arm: ResearchBook(arm, policy.initial_tao_rao) for arm in (STRATEGY, MOMENTUM, CASH)}
    pins = []
    for frame in archive.frames:
        if frame.block < archive.spec.test_from:
            continue  # Context may warm up here; no book is fit, traded or tuned before the holdout.
        lives = by_block[frame.block]
        pin = Pin.at(archive, frame, rows, lives, policy)
        for book in books.values():
            book.advance(pin)
        pins.append({"block": frame.block, "hash": frame.block_hash, "scenario_blocks": pin.scenarios.blocks,
                     "markets": {life: r.evidence() for life, r in pin.readings.items()}})
    gaps = 0
    if pins:
        stride = archive.spec.stride_blocks
        start = max(archive.spec.test_from, archive.frames[0].block)
        expected_slots = (pins[-1]["block"] - start) // stride + 1
        gaps = expected_slots - len(pins)
    return {
        "version": REPLAY_VERSION, "execution_enabled": False, "network": archive.network, "data_kind": archive.data_kind,
        "dataset_revision": archive.dataset_revision, "input_sha256": payload_checksum(archive.model_dump_json()),
        "policy": policy.model_dump(mode="json"), "policy_sha256": payload_checksum(policy.model_dump_json()),
        "study_spec": archive.spec.model_dump(mode="json"), "holdout_frames": len(pins), "missing_grid_slots": gaps,
        "market_evidence": pins, "arms": {key: book.report(policy.initial_tao_rao, gaps) for key, book in books.items()},
        "adaptive_learning": {"evaluated": False, "reason": "no_validated_counterfactual_rewards_or_execution_simulator"},
    }
