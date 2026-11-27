"""SDK 11 client adapter. Opens one async client and never submits."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from typing import Any, Awaitable, Callable

from app.blockchain.parse import RuntimeLabel, parse_last_runtime_upgrade
from app.blockchain.rpc_pace import observe
from app.config.settings import ChainSettings
from app.core.errors import ChainUnavailable, RuntimeUnsupported

Opener = Callable[[ChainSettings], Any]


class SdkChainReader:
    def __init__(self, settings: ChainSettings, opener: Opener | None = None) -> None:
        self._settings = settings
        self._opener = opener or _open_subtensor
        self._context: Any = None
        self._client: Any = None

    async def connect(self) -> int:
        self._context = self._opener(self._settings)
        try:
            self._client = await self._context.__aenter__()
            spec = int(await self._guard(self._client.spec_version(), "spec_version"))
            # The head spec is reported, not enforced. assemble refuses a block whose own runtime has no profile.
            if not self._settings.allow_fast_blocks and await self._guard(self._client.is_fast_blocks(), "is_fast_blocks"):
                raise RuntimeUnsupported("fast-block runtime is disabled")
            return spec
        except Exception:
            await self.close()
            raise

    async def close(self) -> None:
        context, self._context, self._client = self._context, None, None
        if context is not None:
            await context.__aexit__(None, None, None)

    async def block_time(self) -> float:
        return float(await self._guard(self._client.block_time(), "block_time"))

    async def finalized_headers(self):
        """Yield finalized headers. A dropped subscription becomes ChainUnavailable so the caller reconnects."""
        try:
            async for header in self._client.blocks(finalized=True):
                raw = header.raw or {}
                yield {
                    "number": header.number,
                    "parent_hash": header.parent_hash,
                    "hash": raw.get("hash"),
                }
        except Exception as exc:
            if isinstance(exc, (ChainUnavailable, RuntimeUnsupported)):
                raise
            if _is_missing_storage(exc):
                raise RuntimeUnsupported(str(exc)) from exc
            if _is_transport(exc) or _is_chain_request_error(exc):
                raise ChainUnavailable(str(exc)) from exc
            raise

    async def spec_version(self) -> int:
        return int(await self._guard(self._client.spec_version(), "spec_version"))

    async def executing_spec(self, height: int) -> RuntimeLabel:
        return parse_last_runtime_upgrade(await self.storage("System", "LastRuntimeUpgrade", [], height))

    async def finalized_height(self) -> int:
        return int(await self._guard(self._client.finalized_block(), "finalized_block"))

    async def block(self, height: int) -> dict:
        info = await self._guard(self._client.block_info(height), "block")
        if info is None:
            raise ChainUnavailable(f"block {height} was not returned")
        header = dict(info.header)
        header["number"] = info.number
        header["hash"] = info.hash
        if info.timestamp is not None:
            header["timestamp_ms"] = int(info.timestamp.timestamp() * 1000)
        header["extrinsics"] = list(info.extrinsics)
        return header

    async def events(self, height: int) -> list:
        value = await self._guard(self._client.query(("System", "Events"), None, block=height), "System.Events")
        return list(value or [])

    async def storage(self, pallet: str, item: str, keys: list, height: int):
        params = list(keys) if keys else None
        return await self._guard(self._client.query((pallet, item), params, block=height), f"{pallet}.{item}")

    async def runtime(self, api: str, method: str, params, height: int):
        return await self._guard(self._client.runtime((api, method), params, block=height), f"{api}.{method}")

    async def map(self, pallet: str, item: str, height: int) -> list:
        value = await self._guard(self._client.query_map((pallet, item), None, block=height), f"{pallet}.{item}")
        return list(value or [])

    async def metadata_digests(self, height: int) -> dict:
        """Digests of the runtime at `height`. Used only to decide whether the seeded decoder still fits."""
        import json

        from app.blockchain.adaptation import digests_from_capture

        raw = self._client._substrate.raw
        block_hash = await self._guard(raw.get_block_hash(height), "block_hash")
        codec = await self._guard(raw._runtimes.codec_at(block_hash), "codec_at")
        capture = {
            "ir": codec.metadata_ir().to_dict(),
            "registry": json.loads(codec._rt.registry_json()),
            "apis": codec.runtime_api_map,
        }
        return {
            "digests": digests_from_capture(capture),
            "metadata_sha256": hashlib.sha256(json.dumps(capture, sort_keys=True, default=str).encode()).hexdigest(),
        }

    async def _guard(self, awaitable: Awaitable[Any], method: str) -> Any:
        started = time.perf_counter()
        try:
            return await awaitable
        except RuntimeUnsupported:
            raise
        except Exception as exc:
            if _is_missing_storage(exc):
                raise RuntimeUnsupported(str(exc)) from exc
            if _is_transport(exc) or _is_chain_request_error(exc):
                raise ChainUnavailable(str(exc)) from exc
            raise
        finally:
            observe(method, time.perf_counter() - started)


def _open_subtensor(settings: ChainSettings):
    import bittensor as bt

    return bt.Subtensor(
        settings.endpoint,
        fallback_endpoints=list(settings.fallback_endpoints),
        archive_endpoints=list(settings.archive_endpoints),
        retry_forever=False,
    )


def _is_missing_storage(exc: BaseException) -> bool:
    return type(exc).__name__ == "StorageFunctionNotFound"


def _is_chain_request_error(exc: BaseException) -> bool:
    """A public chain-client request failure, including an archive timeout. The name is matched so this module does not import bittensor."""
    return type(exc).__name__ == "ChainError" and type(exc).__module__.startswith("bittensor")


def _is_transport(exc: BaseException) -> bool:
    if isinstance(exc, (OSError, ConnectionError, TimeoutError, asyncio.TimeoutError)):
        return True
    if any(cls.__name__ == "RpcConnectionError" and cls.__module__.startswith("bittensor") for cls in type(exc).__mro__):
        return True
    module = type(exc).__module__
    return module.startswith("websockets") or module.startswith("bittensor._transport")
