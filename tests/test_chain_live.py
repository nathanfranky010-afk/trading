"""Optional Finney smoke. Skipped unless BTIS_LIVE_TESTS=1."""

from __future__ import annotations

import asyncio
import os

import pytest

from app.blockchain.market import MarketStateReader
from app.blockchain.sdk import SdkChainReader
from app.config.loader import load_config, project_root

pytestmark = pytest.mark.skipif(
    os.environ.get("BTIS_LIVE_TESTS") != "1",
    reason="set BTIS_LIVE_TESTS=1 to open a read-only Finney session",
)


def test_live_spec_and_finalized_height() -> None:
    settings = load_config(
        project_root() / "config" / "base.yaml",
        require_database=False,
        environ={},
        env_file=project_root() / ".env.missing",
    )

    async def run() -> tuple[int, int, int, int | None]:
        reader = SdkChainReader(settings.chain)
        spec = await reader.connect()
        try:
            height = await reader.finalized_height()
            market = MarketStateReader(reader)
            infos = await market.dynamic_info_all(height)
            gamma = await market.gamma_bits(1, height)
            return spec, height, len(infos), gamma
        finally:
            await reader.close()

    spec, height, count, gamma = asyncio.run(run())
    print(f"spec={spec} finalized={height} dynamic_info_count={count} gamma_bits={gamma}")
    assert spec == 491
    assert height > 9_541_273
    assert count >= 129
    assert gamma is not None and gamma > 0
