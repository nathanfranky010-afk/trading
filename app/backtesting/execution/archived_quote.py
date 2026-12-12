"""Adapt a sealed BTIS quote to the existing runtime settlement model. No provider or curve."""

from dataclasses import dataclass
from datetime import timedelta
from fractions import Fraction
from math import floor

from app.analytics.quant_archive import Capture, Frame
from app.backtesting.execution.runtime_quote import QuoteRequest, QuotedFill, StoredQuote, settle_quote
from app.strategy.contracts import QuoteEstimate


@dataclass(frozen=True)
class Receipt:
    quote: QuoteEstimate
    fill: QuotedFill
    age_us: int
    impact: Fraction
    block_hash: str
    spec_version: int
    source_id: str
    extra_cost: int
    half_spread_bps: int = 0

    def spread_cost(self, tao_notional: int) -> int:
        """Optional adverse scenario in TAO, separate from observed runtime costs."""
        return (tao_notional * self.half_spread_bps + 9_999) // 10_000

    @property
    def debit(self) -> int:
        """Cash committed to a buy, including the separate non-swap cost."""
        return self.quote.size_rao + self.extra_cost + self.spread_cost(self.quote.size_rao)

    @property
    def proceeds(self) -> int:
        """Liquid TAO from a sell after its separate non-swap cost."""
        return self.quote.output_rao - self.extra_cost - self.spread_cost(self.quote.output_rao)

    def stressed_proceeds(self, haircut: Fraction) -> int:
        output = floor(self.quote.output_rao * (1 - haircut))
        return output - self.extra_cost - self.spread_cost(output)

    def evidence(self):
        q = self.quote
        spread = {}
        if self.half_spread_bps:
            notional = q.size_rao if q.direction == "tao_to_alpha" else q.output_rao
            spread = {"modeled_half_spread_bps": self.half_spread_bps, "modeled_spread_tao_rao": self.spread_cost(notional)}
        return {
            **spread,
            "direction": q.direction, "input_rao": q.size_rao, "output_rao": q.output_rao,
            "fee_rao": q.fee_rao, "fee_asset": self.fill.fee_asset, "non_swap_cost_tao_rao": self.extra_cost,
            "slippage_tao_rao": q.slippage_rao, "impact_ratio": str(self.impact),
            "reported_impact": str(q.price_impact), "cost_vs_spot_tao_rao": self.fill.cost_vs_spot_rao,
            "quote_model": q.model_version, "settlement_model": self.fill.model_version,
            "spec_version": self.spec_version, "block": q.block_number, "block_hash": self.block_hash,
            "lifecycle_id": q.lifecycle_id, "source_id": self.source_id, "quoted_at": q.quoted_at.isoformat(),
            "age_microseconds": self.age_us, "fee_check": self.fill.fee_check,
        }


def receipt(frame: Frame, capture: Capture, direction: str, size: int, max_age: int, extra_cost: int, *, half_spread_bps: int = 0):
    if frame.runtime_spec_version is None:
        return None, "missing_runtime_spec"
    q = capture.quote(direction, size)
    if q is None:
        return None, "missing_exact_quote"
    age = (frame.decision_at - q.quoted_at) // timedelta(microseconds=1)
    if not 0 <= age <= max_age * 1_000_000:
        return None, "stale_quote"
    if q.slippage_rao is None or q.price_impact is None:
        return None, "missing_slippage_or_impact"
    market = capture.market
    request = QuoteRequest(market.lifecycle_id, capture.netuid, frame.block, direction, size)
    stored = StoredQuote(q.lifecycle_id, q.block_number, direction, size, q.output_rao, q.fee_rao)
    fill = settle_quote(request, stored, market_kind="alpha_amm", spec_version=frame.runtime_spec_version,
                        fee_rate=market.fee_rate, spot_rao=market.spot_price_rao)
    if fill.status != "filled":
        return None, fill.reason
    if fill.fee_check == "mismatch":
        return None, "runtime_fee_mismatch"
    # Both operands must be TAO. In particular, never divide TAO slippage by a SELL's alpha input.
    denominator = size if direction == "tao_to_alpha" else q.output_rao + q.slippage_rao
    impact = Fraction(q.slippage_rao, denominator)
    return Receipt(q, fill, age, impact, frame.block_hash, frame.runtime_spec_version, market.source_id, extra_cost, half_spread_bps), None
