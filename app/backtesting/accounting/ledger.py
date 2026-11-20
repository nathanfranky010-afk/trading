"""In-memory ledger. Balances are the sum of the legs, and a missing mark stays missing."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.core.errors import ConfigError
from app.database.models.base import RAO_PER_TAO


@dataclass(frozen=True)
class Leg:
    ref: str
    asset: str
    lifecycle_id: int | None
    debit_rao: int | None
    credit_rao: int | None


class Ledger:
    """TAO cash and alpha longs. A sell cannot take the alpha position below zero."""

    def __init__(self) -> None:
        self.legs: list[Leg] = []
        self._tao = 0
        self._alpha: dict[int, int] = {}
        self._cost: dict[int, int] = {}
        self.realized_tao_rao = 0

    def deposit(self, ref: str, tao_rao: int) -> None:
        _positive(tao_rao)
        self._credit(ref, "TAO", None, tao_rao)
        self._tao += tao_rao

    def withdraw(self, ref: str, tao_rao: int) -> None:
        _positive(tao_rao)
        if tao_rao > self._tao:
            raise ConfigError("insufficient_tao")
        self._debit(ref, "TAO", None, tao_rao)
        self._tao -= tao_rao

    def reject(self, ref: str) -> None:
        """A rejected order posts no legs."""
        del ref

    def post_buy(self, ref: str, lifecycle_id: int, gross_tao_rao: int, alpha_out_rao: int) -> None:
        """Gross TAO includes the fee. The fee is not posted again."""
        _positive(gross_tao_rao)
        _positive(alpha_out_rao)
        if gross_tao_rao > self._tao:
            raise ConfigError("insufficient_tao")
        self._debit(ref, "TAO", None, gross_tao_rao)
        self._credit(ref, "ALPHA", lifecycle_id, alpha_out_rao)
        self._tao -= gross_tao_rao
        self._alpha[lifecycle_id] = self._alpha.get(lifecycle_id, 0) + alpha_out_rao
        self._cost[lifecycle_id] = self._cost.get(lifecycle_id, 0) + gross_tao_rao

    def post_sell(self, ref: str, lifecycle_id: int, gross_alpha_rao: int, tao_out_rao: int) -> None:
        """Gross alpha includes the fee. Proceeds are the observed TAO output only."""
        _positive(gross_alpha_rao)
        if tao_out_rao < 0:
            raise ConfigError("negative_amount")
        held = self._alpha.get(lifecycle_id, 0)
        if gross_alpha_rao > held:
            raise ConfigError("insufficient_alpha")
        cost = self._cost.get(lifecycle_id, 0)
        removed = cost if gross_alpha_rao == held else (gross_alpha_rao * cost) // held
        self._debit(ref, "ALPHA", lifecycle_id, gross_alpha_rao)
        if tao_out_rao:
            self._credit(ref, "TAO", None, tao_out_rao)
        self._alpha[lifecycle_id] = held - gross_alpha_rao
        self._cost[lifecycle_id] = cost - removed
        self._tao += tao_out_rao
        self.realized_tao_rao += tao_out_rao - removed

    def post_emission(self, ref: str, lifecycle_id: int, alpha_rao: int, *, ownership_observed: bool) -> None:
        """An emission credits alpha only when ownership was observed. It does not add TAO cost."""
        if not ownership_observed or alpha_rao <= 0:
            return
        self._credit(ref, "ALPHA", lifecycle_id, alpha_rao)
        self._alpha[lifecycle_id] = self._alpha.get(lifecycle_id, 0) + alpha_rao

    def liquidate(self, ref: str, spots_rao: dict[int, int | None]) -> None:
        """Close a long at a supplied spot. Integer division rounds the proceeds down. A missing spot is left open."""
        for lifecycle_id, held in tuple(self._alpha.items()):
            if held <= 0:
                continue
            spot = spots_rao.get(lifecycle_id)
            if spot is None:
                continue
            if spot < 0:
                raise ConfigError("negative_amount")
            self.post_sell(ref, lifecycle_id, held, (held * spot) // RAO_PER_TAO)

    def tao_balance(self) -> int:
        return self._tao

    def alpha_balance(self, lifecycle_id: int) -> int:
        return self._alpha.get(lifecycle_id, 0)

    def equity_tao_rao(self, spots_rao: dict[int, int | None]) -> int | None:
        """Cash plus marked alpha. One missing spot makes the total unknown."""
        marked = 0
        for lifecycle_id, held in self._alpha.items():
            if held == 0:
                continue
            spot = spots_rao.get(lifecycle_id)
            if spot is None:
                return None
            marked += (held * spot) // RAO_PER_TAO
        return self._tao + marked

    def equity_usd(self, spots_rao: dict[int, int | None], tao_usd: Decimal | None) -> Decimal | None:
        equity = self.equity_tao_rao(spots_rao)
        if equity is None or tao_usd is None:
            return None
        return (Decimal(equity) / Decimal(RAO_PER_TAO)) * tao_usd

    def unrealized_tao_rao(self, lifecycle_id: int, spot_rao: int | None) -> int | None:
        held = self._alpha.get(lifecycle_id, 0)
        if held == 0:
            return 0
        if spot_rao is None:
            return None
        return ((held * spot_rao) // RAO_PER_TAO) - self._cost.get(lifecycle_id, 0)

    def reconcile(self) -> None:
        """Rebuild each balance from the legs. A leg has one side."""
        tao = 0
        alpha: dict[int, int] = {}
        for leg in self.legs:
            if (leg.debit_rao is None) == (leg.credit_rao is None):
                raise ConfigError("leg must have one side")
            signed = (leg.credit_rao or 0) - (leg.debit_rao or 0)
            if leg.asset == "TAO":
                tao += signed
            elif leg.asset == "ALPHA" and leg.lifecycle_id is not None:
                alpha[leg.lifecycle_id] = alpha.get(leg.lifecycle_id, 0) + signed
            else:
                raise ConfigError("unknown asset")
        if tao != self._tao:
            raise ConfigError("tao balance does not match the legs")
        keys = set(self._alpha) | set(alpha)
        for lifecycle_id in keys:
            if alpha.get(lifecycle_id, 0) != self._alpha.get(lifecycle_id, 0):
                raise ConfigError("alpha balance does not match the legs")

    def _credit(self, ref: str, asset: str, lifecycle_id: int | None, amount: int) -> None:
        self.legs.append(Leg(ref, asset, lifecycle_id, None, amount))

    def _debit(self, ref: str, asset: str, lifecycle_id: int | None, amount: int) -> None:
        self.legs.append(Leg(ref, asset, lifecycle_id, amount, None))


def _positive(amount: int) -> None:
    if amount <= 0:
        raise ConfigError("amount must be positive")
