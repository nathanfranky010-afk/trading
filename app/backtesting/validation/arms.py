"""Predeclared validation arms sharing the quote-backed research ledger and sizing gates."""

from dataclasses import dataclass
from fractions import Fraction

from app.analytics.quant_features import sides
from app.backtesting.adaptive_portfolio import ResearchBook
from app.backtesting.adaptive_sizing import choose_size
from app.strategy.adaptive_portfolio import CASH, MOMENTUM, STRATEGY
from app.strategy.momentum import MomentumStrategy

PASSIVE = "single-lot-buy-and-hold-v1"
NATIVE = "btss-momentum-0"
FACTORS = ("momentum_window", "flow_share", "liquidity_change", "relative_strength")


@dataclass(frozen=True)
class Rule:
    name: str
    factors: tuple[str, ...] = ()
    votes: int = 1
    regime_gate: bool = False


def combined(votes, gated):
    family = "regime" if gated else "combined"
    return Rule(f"{family}-{votes}-of-{len(FACTORS)}-v1", FACTORS, votes, gated)


TRIALS = tuple(combined(k, gated) for gated in (False, True) for k in range(1, len(FACTORS) + 1))
CONTROLS = (Rule(CASH), Rule(PASSIVE), Rule(NATIVE), Rule(STRATEGY),
            *(Rule("factor-" + name, (name,)) for name in FACTORS))


class ComparisonBook(ResearchBook):
    """Only the signal differs; marking, settlement and native-unit accounting are shared."""

    def __init__(self, rule, initial, rows, delay):
        super().__init__(rule.name, initial, delay_slots=delay)
        self.rule = rule
        self.rows = rows
        self.momentum = MomentumStrategy() if rule.name == NATIVE else None

    def signal(self, pin, life, held):
        reading = pin.readings[life]
        if self.momentum is not None:
            end, stride = pin.frame.block, pin.frame.stride_blocks
            closes, volumes = [], []
            for block in range(end - (self.momentum.lookback - 1) * stride, end + 1, stride):
                row = self.rows.get((block, life))
                cap = row.capture if row else None
                buys, sells = sides(cap)
                closes.append(cap.market.spot_price_rao if cap else None)
                volumes.append(None if buys is None or sells is None else buys + sells)
            d = self.momentum.evaluate_bars(tuple(closes), tuple(volumes), reading.row.value("net_flow_rao"), held)
            return d.action, ["btss-momentum"], d.reasons[0]
        if self.arm == PASSIVE:
            return "BUY", [], "first_pin_fixed_lifecycle"
        if any(reading.row.value(f) is None for f in self.rule.factors):
            return "HOLD", [], "unknown_factor"
        positive = [f for f in self.rule.factors if reading.row.value(f) > (Fraction(1, 2) if f == "relative_strength" else 0)]
        if self.rule.regime_gate:
            trend, vol = reading.regime["trend"], reading.regime["volatility"]
            if trend is None or vol is None:
                return "HOLD", positive, "unknown_regime"
            if trend != "uptrend" or vol == "high":
                return "SELL", positive, "regime_gate"
        if len(positive) >= self.rule.votes:
            return "BUY", positive, "factor_confirmation"
        return "SELL", positive, "factor_reversal"

    def plan(self, pin, marks):
        holdings, entries = [], []
        for life in sorted(self.entry_cost):
            if self.arm == PASSIVE:
                holdings.append({"lifecycle_id": life, "action": "HOLD" if life in marks.quotes else "HOLD_UNPRICED"})
                continue
            review = self.review_holding(pin, life, marks, ())
            if review["action"] == "HOLD":
                action, _, reason = self.signal(pin, life, True)
                if action == "SELL":
                    self.schedule(pin, life, "SELL", self.ledger.alpha_balance(life), reason)
                    review.update(action="SELL_NEXT_PIN", reasons=[reason])
            holdings.append(review)
        if self.pending or self.halted or marks.equity is None:
            return holdings, entries
        lives = sorted(pin.readings.keys() - self.entry_cost.keys())
        if self.arm == PASSIVE:
            # The universe is frozen once, before looking at later quotes or subsequent winners.
            lives = [] if self.frames else lives[:1]
        options = []
        for life in lives:
            action, factors, reason = self.signal(pin, life, False)
            record = {"lifecycle_id": life, "action": "ABSTAIN", "reason": reason, "positive_factors": factors}
            entries.append(record)
            if action != "BUY":
                continue
            choice, denial = choose_size(pin, MOMENTUM, life, self.ledger.tao_balance(), marks.values, self.peak, Fraction(0))
            if choice is None:
                record["reason"] = denial
            else:
                options.append((len(factors), -life, choice, record))
        if options:
            _, _, choice, record = max(options, key=lambda option: option[:2])
            record["action"] = "BUY_NEXT_PIN"
            self.schedule(pin, choice.life, "BUY", choice.buy.quote.size_rao, record["reason"], Fraction(0))
        return holdings, entries


def start_book(rule, initial, rows, delay):
    if rule.name in {STRATEGY, CASH}:
        return ResearchBook(rule.name, initial, delay_slots=delay)
    return ComparisonBook(rule, initial, rows, delay)
