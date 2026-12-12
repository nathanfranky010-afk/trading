"""Quote-sized portfolio choices at one pin. Decision and fill use the same capital gates."""

from dataclasses import dataclass, field
from fractions import Fraction
from math import ceil, floor

from app.analytics.quant_archive import Archive, Frame
from app.backtesting.execution.archived_quote import Receipt, receipt
from app.risk.capital import purchase_plan
from app.risk.portfolio_tail import ScenarioWindow
from app.strategy.adaptive_portfolio import MOMENTUM, STRATEGY, PortfolioPolicy, Reading, read_market


@dataclass(frozen=True)
class ExitStress:
    haircut_rao: int
    worst_receipt: Receipt | None
    observed_slots: int

    @property
    def proceeds(self):
        if self.worst_receipt is None:
            return self.haircut_rao
        return min(self.haircut_rao, self.worst_receipt.proceeds)

    def evidence(self):
        return {"haircut_net_exit_rao": self.haircut_rao, "historical_exact_slots": self.observed_slots,
                "worst_historical_exit": self.worst_receipt.evidence() if self.worst_receipt else None}


@dataclass
class Pin:
    frame: Frame
    readings: dict[int, Reading]
    scenarios: ScenarioWindow
    policy: PortfolioPolicy
    extra_cost: int
    prior: dict = field(default_factory=dict)
    half_spread_bps: int = 0
    _quotes: dict = field(default_factory=dict, init=False, repr=False)
    _stress: dict = field(default_factory=dict, init=False, repr=False)

    @classmethod
    def at(cls, archive: Archive, frame: Frame, rows, lives, policy: PortfolioPolicy):
        readings = {life: read_market(archive, frame, rows, life) for life in lives}
        scenarios = ScenarioWindow.at(rows, frame.block, lives, frame.stride_blocks, policy.risk_lookback)
        prior = {life: [rows[b, life] for b in scenarios.blocks[:-1] if (b, life) in rows] for life in lives}
        return cls(frame, readings, scenarios, policy, archive.spec.extra_cost_per_leg_rao, prior)

    def quote(self, life, direction, size):
        if life not in self.readings:
            return None, "unobserved_lifecycle"
        key = (life, direction, size)
        if key not in self._quotes:
            capture = self.readings[life].row.capture
            self._quotes[key] = receipt(self.frame, capture, direction, size, self.policy.max_quote_age_seconds,
                                        self.extra_cost, half_spread_bps=self.half_spread_bps)
        return self._quotes[key]

    def liquidation(self, life, size):
        sell, reason = self.quote(life, "alpha_to_tao", size)
        if sell is not None and sell.proceeds < 0:
            return None, "exit_not_self_funding"
        return sell, reason

    def exit_stress(self, life, current):
        """The older receipts are scenarios only. Never use one for a current mark or sale."""
        size = current.quote.size_rao
        key = (life, size)
        if key not in self._stress:
            previous = []
            for row in self.prior.get(life, ()):
                if row.frame.runtime_spec_version != self.frame.runtime_spec_version:
                    continue
                q, _ = receipt(row.frame, row.capture, "alpha_to_tao", size, self.policy.max_quote_age_seconds,
                               self.extra_cost, half_spread_bps=self.half_spread_bps)
                if q is not None:
                    previous.append(q)
            self._stress[key] = ExitStress(current.stressed_proceeds(Fraction(self.policy.stress_haircut)),
                                          min(previous, key=lambda q: q.proceeds, default=None), len(previous))
        return self._stress[key]


@dataclass(frozen=True)
class Choice:
    life: int
    buy: Receipt
    sell: Receipt
    stress: ExitStress
    expected_gain: int
    risk_adjusted_gain: int
    position_es: int
    portfolio_es: int
    cap: dict

    def evidence(self):
        return {
            "lifecycle_id": self.life, "buy": self.buy.evidence(), "cash_debit_rao": self.buy.debit,
            "expected_entry_cost_vs_spot_rao": self.buy.fill.cost_vs_spot_rao + self.buy.debit - self.buy.quote.size_rao,
            "full_exit": self.sell.evidence(), "net_exit_rao": self.sell.proceeds, "stressed_net_exit_rao": self.stress.proceeds,
            "stress_evidence": self.stress.evidence(),
            "round_trip_cost_rao": self.buy.debit - self.sell.proceeds, "expected_net_gain_rao": self.expected_gain,
            "risk_adjusted_net_gain_rao": self.risk_adjusted_gain, "position_es_rao": self.position_es,
            "portfolio_es_rao": self.portfolio_es, "capital_inputs": self.cap,
        }


def outlook(value, forecast, entry_drag, es, aversion):
    if forecast is None or es is None:
        return None
    gain = floor(value * forecast) - entry_drag
    return gain, gain - ceil(max(0, es) * Fraction(aversion))


def _concentration(pin, values, equity):
    limits = pin.policy.capital
    if equity <= 0 or sum(values.values()) > equity * Fraction(limits.max_total_share):
        return "post_trade_total_exposure"
    if max(values.values()) > equity * Fraction(limits.max_subnet_share):
        return "post_trade_subnet_exposure"
    for life, value in values.items():
        peers = pin.scenarios.correlations(life, values.keys() - {life})
        if None in peers.values():
            return "missing_portfolio_correlation"
        exposure = value + sum(values[p] * max(0, Fraction(rho)) for p, rho in peers.items())
        if exposure > equity * Fraction(limits.max_correlated_share):
            return "post_trade_correlated_exposure"
    return None


def _at_size(pin, arm, life, size, values, equity, peak, forecast, cap):
    buy, reason = pin.quote(life, "tao_to_alpha", size)
    if buy is None:
        return None, reason
    sell, reason = pin.liquidation(life, buy.quote.output_rao)
    if sell is None:
        return None, "full_exit:" + reason
    policy = pin.policy
    impact_limit = Fraction(policy.capital.max_price_impact)
    if max(buy.impact, Fraction(buy.quote.price_impact), sell.impact) > impact_limit:
        return None, "size_impact_cap"
    stress = pin.exit_stress(life, sell)
    if buy.debit - stress.proceeds > equity * Fraction(policy.risk_fraction):
        return None, "stressed_risk_budget"
    drag = buy.debit - sell.proceeds
    post_equity = equity - drag
    if peak - post_equity >= peak * Fraction(policy.capital.max_drawdown_fraction):
        return None, "post_trade_drawdown"
    projected = {**values, life: sell.proceeds}
    violation = _concentration(pin, projected, post_equity)
    if violation:
        return None, violation
    # The one-time TAO exit cost is fixed; market returns change gross swap proceeds, not that fee.
    sensitivities = {asset: net + pin.extra_cost for asset, net in projected.items()}
    total_es = pin.scenarios.portfolio_es(sensitivities, policy.es_confidence, entry_drag=drag)
    if total_es is None:
        return None, "missing_joint_scenarios"
    if total_es > equity * Fraction(policy.max_es_fraction):
        return None, "portfolio_es_cap"
    gross_exit = sell.proceeds + sell.extra_cost
    single_es = pin.scenarios.portfolio_es({life: gross_exit}, policy.es_confidence, entry_drag=drag)
    expectation = outlook(gross_exit, forecast, drag, single_es, policy.risk_aversion)
    if expectation is None:
        return None, "unknown_outlook"
    gain, score = expectation
    if arm == STRATEGY and score <= 0:
        return None, "nonpositive_risk_adjusted_edge"
    return Choice(life, buy, sell, stress, gain, score, single_es, total_es, cap), None


def choose_size(pin: Pin, arm, life, cash, values, peak, forecast, *, fixed_size=None, funded=None):
    """Choose only among actual receipts. At the fill pin the input size is immutable."""
    if life not in pin.readings:
        return None, "unobserved_lifecycle"
    p = pin.policy
    cap = pin.readings[life].row.capture
    plan = purchase_plan(
        p.capital, initial_rao=p.initial_tao_rao, cash_rao=cash, reserved_rao=0, values=values,
        pending={}, correlations=pin.scenarios.correlations(life, values), lifecycle_id=life,
        pool_rao=cap.market.tao_reserve_rao, peak_rao=peak, risk=p.risk_fraction, stop=p.stop_fraction,
    )
    if plan.reason:
        return None, plan.reason
    ceiling = plan.size_rao if funded is None else min(plan.size_rao, funded)
    # Invert gross cost including the rounded-up adverse spread and separate flat cost.
    max_swap = (ceiling - pin.extra_cost) * 10_000 // (10_000 + pin.half_spread_bps)
    if fixed_size is None:
        sizes = sorted({q.size_rao for q in cap.eligible_quotes("tao_to_alpha") if q.size_rao <= max_swap}, reverse=True)
    elif fixed_size <= max_swap:
        sizes = [fixed_size]
    else:
        return None, "fixed_size_exceeds_cap"
    best = None
    first_failure = None
    for size in sizes:
        choice, reason = _at_size(pin, arm, life, size, values, plan.inputs["equity_rao"], peak, forecast, plan.inputs)
        if choice is None:
            first_failure = first_failure or reason
        elif arm == MOMENTUM:
            return choice, None  # Size-matched baseline uses the largest admissible receipt.
        elif best is None or choice.risk_adjusted_gain > best.risk_adjusted_gain:
            best = choice
    return (best, None) if best is not None else (None, first_failure or "no_quoted_size_within_cap")
