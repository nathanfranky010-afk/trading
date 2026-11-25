"""Adapter behavior with a fake client. These tests do not open a socket."""

from __future__ import annotations

import asyncio

import pytest

from app.blockchain.market import MarketStateReader
from app.blockchain.sdk import SdkChainReader
from app.blockchain.session import Checkpoint, commit_height, observe_finalized
from app.blockchain.spec_gate import require_supported, spec_status
from app.config.settings import ChainSettings
from app.core.errors import ChainUnavailable, ParseError, RuntimeUnsupported

RAO = 1_000_000_000


def _settings(**overrides) -> ChainSettings:
    raw = {
        "network": "finney",
        "endpoint": "wss://entrypoint-finney.opentensor.ai:443",
        "fallback_endpoints": [
            "wss://lite.chain.opentensor.ai:443",
            "wss://lite.sub.latent.to:443",
        ],
        "archive_endpoints": [
            "wss://archive.chain.opentensor.ai:443",
            "wss://archive.sub.latent.to:443",
        ],
        "retry_forever": False,
        "allow_fast_blocks": False,
    }
    raw.update(overrides)
    return ChainSettings.model_validate(raw)


class _Client:
    def __init__(self, spec: int = 491, fast: bool = False) -> None:
        self.spec = spec
        self.fast = fast
        self.queries: list[tuple] = []

    async def spec_version(self) -> int:
        return self.spec

    async def is_fast_blocks(self) -> bool:
        return self.fast

    async def finalized_block(self) -> int:
        return 9_541_273

    async def query(self, item, params, *, block):
        self.queries.append((item, params, block))
        if item == ("SubtensorModule", "SubnetGammaIn"):
            raise StorageFunctionNotFound("storage function SubtensorModule.SubnetGammaIn not found")
        if item == ("SubtensorModule", "SubnetGammaPrice"):
            return {"bits": 108763626747922982}
        raise AssertionError(item)

    async def runtime(self, method, params, *, block):
        self.queries.append((method, params, block))
        if method == ("SwapRuntimeApi", "current_alpha_price"):
            return 5941902
        if method == ("SwapRuntimeApi", "current_alpha_price_all"):
            return [{"netuid": 1, "price": 5941902}, {"netuid": 0, "price": RAO}]
        if method == ("SwapRuntimeApi", "sim_swap_tao_for_alpha"):
            return {
                "tao_amount": params["tao"],
                "alpha_amount": 2,
                "tao_fee": (params["tao"] * 33) // 65535,
                "alpha_fee": 0,
                "tao_slippage": 0,
                "alpha_slippage": 0,
            }
        if method == ("SubnetInfoRuntimeApi", "get_all_dynamic_info"):
            return [{"netuid": 0}, {"netuid": 1}]
        raise AssertionError(method)

    async def block_info(self, block):
        raise AssertionError(block)

    async def query_map(self, item, params, *, block):
        return []


class StorageFunctionNotFound(ValueError):
    pass


class _Context:
    def __init__(self, client: _Client) -> None:
        self.client = client
        self.exited = False

    async def __aenter__(self) -> _Client:
        return self.client

    async def __aexit__(self, *_exc) -> None:
        self.exited = True


def test_supported_spec_passes_and_a_new_spec_fails_the_health_check() -> None:
    assert spec_status(491).supported is True
    assert spec_status(492).supported is True
    assert spec_status(493).supported is True
    require_supported(491)
    require_supported(492)
    require_supported(493)
    require_supported(494)
    require_supported(495)
    assert spec_status(494).supported is True
    assert spec_status(495).supported is True
    assert spec_status(496).supported is False
    with pytest.raises(RuntimeUnsupported, match="496"):
        require_supported(496)


def test_connect_opens_when_the_head_spec_has_no_profile() -> None:
    seen: dict = {}
    context = _Context(_Client(spec=496))

    def opener(settings: ChainSettings) -> _Context:
        seen["endpoint"] = settings.endpoint
        seen["fallback"] = list(settings.fallback_endpoints)
        seen["archive"] = list(settings.archive_endpoints)
        seen["retry_forever"] = settings.retry_forever
        return context

    reader = SdkChainReader(_settings(), opener=opener)

    async def run() -> None:
        assert await reader.connect() == 496
        assert context.exited is False
        await reader.close()

    asyncio.run(run())
    assert context.exited is True
    assert seen["endpoint"] == "wss://entrypoint-finney.opentensor.ai:443"
    assert seen["fallback"][0].startswith("wss://lite.")
    assert seen["archive"]
    assert seen["retry_forever"] is False


def test_an_archive_timeout_is_retried_as_chain_unavailable() -> None:
    class ChainError(Exception):
        pass

    ChainError.__module__ = "bittensor.result"

    class TimingOut:
        async def spec_version(self) -> int:
            return 493

        async def is_fast_blocks(self) -> bool:
            return False

        async def runtime(self, method, params, *, block):
            raise ChainError("Internal error: Request timeout")

    context = _Context(TimingOut())

    async def run() -> None:
        reader = SdkChainReader(_settings(), opener=lambda _settings: context)
        assert await reader.connect() == 493
        with pytest.raises(ChainUnavailable, match="Request timeout"):
            await reader.runtime("SwapRuntimeApi", "current_alpha_price_all", None, 9_544_050)
        await reader.close()

    asyncio.run(run())


def test_fast_blocks_are_rejected_unless_configured() -> None:
    def opener(_settings: ChainSettings) -> _Context:
        return _Context(_Client(fast=True))

    async def run() -> None:
        with pytest.raises(RuntimeUnsupported, match="fast-block"):
            await SdkChainReader(_settings(), opener=opener).connect()
        reader = SdkChainReader(_settings(allow_fast_blocks=True), opener=opener)
        assert await reader.connect() == 491
        await reader.close()

    asyncio.run(run())


def test_disconnect_does_not_advance_the_checkpoint() -> None:
    class Down:
        async def finalized_height(self) -> int:
            raise ChainUnavailable("socket closed")

    checkpoint = Checkpoint(last_block=10, last_hash="0xabc")

    async def run() -> None:
        with pytest.raises(ChainUnavailable):
            await observe_finalized(Down(), checkpoint)

    asyncio.run(run())
    assert checkpoint.last_block == 10
    assert checkpoint.last_hash == "0xabc"
    commit_height(checkpoint, 11, "0xdef")
    assert checkpoint.last_block == 11
    assert checkpoint.last_hash == "0xdef"


def test_market_reads_use_integer_rao_and_gamma_bits() -> None:
    client = _Client()
    context = _Context(client)

    def opener(_settings: ChainSettings) -> _Context:
        return context

    async def run() -> None:
        reader = SdkChainReader(_settings(), opener=opener)
        assert await reader.connect() == 491
        market = MarketStateReader(reader)
        assert await market.alpha_price_rao(1, 9_541_273) == 5_941_902
        prices = await market.alpha_prices_rao(9_541_273)
        assert prices[0] == RAO
        quote = await market.quote_tao_for_alpha(1, RAO, 9_541_273)
        assert quote.tao_rao == RAO
        assert quote.tao_fee_rao == (RAO * 33) // 65535
        assert await market.dynamic_info_all(9_541_273) == [{"netuid": 0}, {"netuid": 1}]
        assert await market.gamma_bits(1, 9_541_273) == 108_763_626_747_922_982
        with pytest.raises(RuntimeUnsupported, match="SubnetGammaIn"):
            await reader.storage("SubtensorModule", "SubnetGammaIn", [1], 9_541_273)
        with pytest.raises(ParseError):
            await market.quote_tao_for_alpha(1, 1.0, 9_541_273)  # type: ignore[arg-type]
        await reader.close()
        assert context.exited is True

    asyncio.run(run())
