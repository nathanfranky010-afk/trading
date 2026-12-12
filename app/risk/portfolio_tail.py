"""Joint historical scenarios for a long-only research book; never used to price a swap."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import ceil, floor

from app.analytics.correlation import pearson


def expected_shortfall_rao(losses: list[int], confidence: Decimal) -> int | None:
    """Average the worst (1-confidence) probability mass, including a fractional boundary sample."""
    if not losses:
        return None
    if not 0 < confidence < 1:
        raise ValueError("ES confidence must be strictly between zero and one")
    descending = sorted(losses, reverse=True)
    mass = len(losses) * (1 - Fraction(confidence))
    count = floor(mass)
    weighted = sum(descending[:count]) + (mass - count) * descending[count]
    return ceil(weighted / mass)  # Round loss upwards, not toward zero.


@dataclass
class ScenarioWindow:
    # Every column uses exactly the same consecutive block grid ending at as_of_block.
    blocks: tuple[int, ...]
    returns: dict[int, tuple[Fraction, ...]]

    @classmethod
    def at(cls, rows, block: int, lifecycles, stride: int, lookback: int):
        pins = tuple(range(block - lookback * stride, block + 1, stride))
        columns = {}
        for life in lifecycles:
            prices = []
            for pin in pins:
                row = rows.get((pin, life))
                spot = row.capture.market.spot_price_rao if row is not None else None
                if spot is None or spot <= 0:
                    break
                prices.append(spot)
            if len(prices) == len(pins):
                columns[life] = tuple(Fraction(b - a, a) for a, b in zip(prices, prices[1:]))
        return cls(pins, columns)

    def portfolio_es(self, values: dict[int, int], confidence: Decimal, *, entry_drag: int = 0) -> int | None:
        if values.keys() - self.returns.keys():
            return None
        losses = [
            entry_drag - sum(floor(amount * self.returns[life][i]) for life, amount in values.items())
            for i in range(len(self.blocks) - 1)
        ]
        return expected_shortfall_rao(losses, confidence)

    def correlations(self, candidate: int, held) -> dict[int, Decimal | None]:
        def decimal(ratio):
            return Decimal(ratio.numerator) / Decimal(ratio.denominator)

        result = {}
        for other in held:
            coefficient = None
            if candidate in self.returns and other in self.returns:
                pairs = [(decimal(a), decimal(b)) for a, b in zip(self.returns[candidate], self.returns[other])]
                coefficient = pearson(pairs, len(pairs))
            result[other] = None if coefficient is None else max(Decimal(-1), min(Decimal(1), coefficient))
        return result
