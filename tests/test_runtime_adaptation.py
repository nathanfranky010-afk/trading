"""A new spec is accepted only when its read set matches spec 495. No chain call is made."""

from __future__ import annotations

import json

import pytest

from app.blockchain.adaptation import REQUIRED_INFO, conclude, judge, readset_changes, remember
from app.blockchain.retrieval import pool_reads
from app.blockchain.runtimes import EXTRA, runtime_profile
from app.config.loader import project_root
from app.core.errors import RuntimeUnsupported


def _digests(spec: int) -> dict:
    path = project_root() / "tests" / "fixtures" / "chain" / "metadata" / f"spec-{spec}.json"
    return json.loads(path.read_text(encoding="utf-8"))["digests"]


def _probes(price: int = 5_000_000) -> dict:
    return {"price": price, "fee_rate": 33, "dynamic_info": {key: 1 for key in REQUIRED_INFO}}


def test_spec_495_matches_the_seeded_read_set() -> None:
    assert judge(_digests(495), "node-subtensor") == "COMPATIBLE"
    assert conclude(_digests(495), "node-subtensor", _probes()) == "COMPATIBLE"
    assert readset_changes(_digests(494), _digests(495)) == []


def test_a_changed_stake_event_is_rejected() -> None:
    digests = _digests(495)
    digests["events"]["SubtensorModule.StakeAdded"] = "0000000000000000"
    assert judge(digests, "node-subtensor") == "INCOMPATIBLE"
    assert conclude(digests, "node-subtensor", _probes()) == "INCOMPATIBLE"
    assert judge(_digests(495), "other-runtime") == "INCOMPATIBLE"


def test_a_matching_read_set_with_a_failed_probe_is_quarantined() -> None:
    assert conclude(_digests(495), "node-subtensor", None) == "QUARANTINED"
    assert conclude(_digests(495), "node-subtensor", {"price": "5", "fee_rate": 33, "dynamic_info": {}}) == "QUARANTINED"


def test_a_compatible_spec_uses_the_seeded_decoder() -> None:
    from app.blockchain.runtimes import EXTRA

    class _Session:
        def __init__(self) -> None:
            self.rows: dict = {}
            self.added: list = []

        def get(self, _model, key):
            return self.rows.get(key)

        def add(self, row) -> None:
            self.added.append(row)
            self.rows[row.spec_version] = row

        def flush(self) -> None:
            return None

    session = _Session()
    try:
        status = remember(session, 496, "node-subtensor", _digests(495), 9_580_481, _probes(), "abc")
        assert status == "COMPATIBLE"
        assert session.added[0].execution_enabled is False
        assert "://" not in session.added[0].evidence
        profile = runtime_profile(496)
        assert profile.stake_formula == "stake-tuple-v1"
        with pytest.raises(RuntimeUnsupported, match="497"):
            runtime_profile(497)
    finally:
        EXTRA.pop(496, None)


def test_pool_reads_stay_on_the_runtime_for_history_and_the_head() -> None:
    assert pool_reads(True) == pool_reads(False)
    assert "SwapRuntimeApi.current_alpha_price_all" in pool_reads(True)
    assert "SubnetTAO" not in pool_reads(True)


def test_a_metadata_fetch_failure_stays_retryable() -> None:
    import asyncio

    from app.blockchain.adaptation import capture_metadata
    from app.core.errors import ChainUnavailable

    class _Reader:
        async def metadata_digests(self, _height: int) -> dict:
            raise TimeoutError("Request timeout")

    with pytest.raises(ChainUnavailable, match="Request timeout"):
        asyncio.run(capture_metadata(_Reader(), 9_580_481))
