"""Market reads through the verified runtime and storage names."""

from __future__ import annotations

from dataclasses import dataclass

from app.blockchain.parse import parse_gamma_bits
from app.blockchain.ports import ChainReader
from app.core.errors import ParseError, RuntimeUnsupported


@dataclass(frozen=True)
class SwapQuote:
    tao_rao: int
    alpha_rao: int
    tao_fee_rao: int
    alpha_fee_rao: int
    tao_slippage_rao: int
    alpha_slippage_rao: int


class MarketStateReader:
    def __init__(self, reader: ChainReader) -> None:
        self._reader = reader
        self._fee_defaults: dict[int, int] = {}

    async def fee_rates(self, netuids: list[int], height: int, spec_version: int) -> dict[int, int]:
        """`Swap.FeeRate` per netuid. Keys absent from the map read the storage default once per spec."""
        explicit = {int(_key(key)): int(value) for key, value in await self._reader.map("Swap", "FeeRate", height)}
        absent = [netuid for netuid in netuids if netuid not in explicit]
        if absent and spec_version not in self._fee_defaults:
            value = await self._reader.storage("Swap", "FeeRate", [absent[0]], height)
            self._fee_defaults[spec_version] = int(value)
        rates = {netuid: explicit[netuid] for netuid in netuids if netuid in explicit}
        for netuid in absent:
            rates[netuid] = self._fee_defaults[spec_version]
        return rates

    async def dynamic_info(self, netuid: int, height: int):
        return await self._reader.runtime(
            "SubnetInfoRuntimeApi", "get_dynamic_info", [netuid], height
        )

    async def dynamic_info_all(self, height: int) -> list:
        value = await self._reader.runtime(
            "SubnetInfoRuntimeApi", "get_all_dynamic_info", [], height
        )
        if not isinstance(value, list):
            raise ParseError("get_all_dynamic_info did not return a list")
        return value

    async def alpha_price_rao(self, netuid: int, height: int) -> int:
        value = await self._reader.runtime(
            "SwapRuntimeApi", "current_alpha_price", [netuid], height
        )
        return int(value)

    async def alpha_prices_rao(self, height: int) -> dict[int, int]:
        rows = await self._reader.runtime(
            "SwapRuntimeApi", "current_alpha_price_all", [], height
        )
        return {int(row["netuid"]): int(row["price"]) for row in rows or []}

    async def quote_tao_for_alpha(self, netuid: int, tao_rao: int, height: int) -> SwapQuote:
        if not isinstance(tao_rao, int):
            raise ParseError("quote amount must be integer rao")
        raw = await self._reader.runtime(
            "SwapRuntimeApi",
            "sim_swap_tao_for_alpha",
            {"netuid": netuid, "tao": tao_rao},
            height,
        )
        return _quote(raw)

    async def quote_alpha_for_tao(self, netuid: int, alpha_rao: int, height: int) -> SwapQuote:
        if not isinstance(alpha_rao, int):
            raise ParseError("quote amount must be integer rao")
        raw = await self._reader.runtime(
            "SwapRuntimeApi",
            "sim_swap_alpha_for_tao",
            {"netuid": netuid, "alpha": alpha_rao},
            height,
        )
        return _quote(raw)

    async def gamma_bits(self, netuid: int, height: int) -> int | None:
        try:
            raw = await self._reader.storage(
                "SubtensorModule", "SubnetGammaPrice", [netuid], height
            )
        except RuntimeUnsupported:
            return None
        return parse_gamma_bits(raw)


def _key(key: object) -> object:
    if isinstance(key, (list, tuple)):
        return key[0]
    return key


def _quote(raw: dict) -> SwapQuote:
    try:
        return SwapQuote(
            tao_rao=int(raw["tao_amount"]),
            alpha_rao=int(raw["alpha_amount"]),
            tao_fee_rao=int(raw["tao_fee"]),
            alpha_fee_rao=int(raw["alpha_fee"]),
            tao_slippage_rao=int(raw["tao_slippage"]),
            alpha_slippage_rao=int(raw["alpha_slippage"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ParseError("swap quote is missing an integer field") from exc
