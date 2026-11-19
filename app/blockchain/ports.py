"""Read-only chain port. Implementations must not sign or submit."""

from __future__ import annotations

from typing import Protocol


class ChainReader(Protocol):
    async def connect(self) -> int:
        """Open the endpoint and return the runtime spec version."""

    async def close(self) -> None:
        """Close the socket."""

    async def spec_version(self) -> int:
        """Connected runtime spec."""

    async def finalized_height(self) -> int:
        """Latest finalized block number."""

    async def block(self, height: int) -> dict:
        """Header, timestamp, and extrinsics for one height."""

    async def events(self, height: int) -> list:
        """System.Events at one height."""

    async def storage(self, pallet: str, item: str, keys: list, height: int):
        """One storage read. Missing items raise RuntimeUnsupported."""

    async def runtime(self, api: str, method: str, params, height: int):
        """One runtime API call."""

    async def map(self, pallet: str, item: str, height: int) -> list:
        """One storage map."""
