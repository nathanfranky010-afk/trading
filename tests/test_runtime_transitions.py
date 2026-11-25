"""Runtime transitions 491 -> 492 -> 493 from captured Finney boundary blocks.

The replay tests open no socket. The database tests roll back on btis_test.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from isolation import BLOCK_CHILDREN, hide_committed

from app.blockchain.parse import RuntimeLabel, parse_last_runtime_upgrade
from app.blockchain.runtimes import PROFILES, SPEC_NAME, runtime_profile
from app.blockchain.spec_gate import SUPPORTED_SPECS, require_supported
from app.collectors.blocks.loop import Header
from app.collectors.blocks.service import assemble, record_unsupported
from app.collectors.blocks.store import checkpoint, rewind_above, stage_block
from app.config.loader import project_root
from app.core.errors import ParseError, RuntimeUnsupported
from app.database.models import Block, RuntimeUpgrade, SystemHealth
from app.processing.flows import FORMULA_VERSIONS as FLOW_VERSIONS
from app.processing.trades import FORMULA_VERSIONS as TRADE_VERSIONS
from app.processing.trades import classify_stake

CHAIN = project_root() / "tests" / "fixtures" / "chain"
TRANSITIONS = CHAIN / "transitions"
EXECUTED_BY = {
    9_542_320: 491,
    9_542_321: 491,
    9_542_322: 492,
    9_549_411: 492,
    9_549_412: 492,
    9_549_413: 493,
}
CODE_UPDATED = {9_542_321: (491, 492), 9_549_412: (492, 493)}
STREAM = "runtime_transition_test"

READ_EVENTS = {
    "SubtensorModule.StakeAdded",
    "SubtensorModule.StakeRemoved",
    "SubtensorModule.StakeTransferred",
    "SubtensorModule.StakeMoved",
    "SubtensorModule.StakeSwapped",
    "SubtensorModule.StakeAndHotkeyTransferred",
    "Balances.Transfer",
    "TransactionPayment.TransactionFeePaid",
    "System.ExtrinsicSuccess",
    "System.ExtrinsicFailed",
    "System.CodeUpdated",
}
READ_STORAGE = {
    "System.Events",
    "System.LastRuntimeUpgrade",
    "Swap.FeeRate",
    "SubtensorModule.SubnetGammaPrice",
    "SubtensorModule.Burn",
    "SubtensorModule.NetworkRegisteredAt",
    "SubtensorModule.NetworksAdded",
    "SubtensorModule.SubnetMechanism",
    "SubtensorModule.SubnetOwner",
    "SubtensorModule.SubnetOwnerHotkey",
    "SubtensorModule.SubnetworkN",
    "SubtensorModule.Tempo",
    "SubtensorModule.TokenSymbol",
}
READ_APIS = {
    "SubnetInfoRuntimeApi.get_dynamic_info",
    "SubnetInfoRuntimeApi.get_all_dynamic_info",
    "SwapRuntimeApi.current_alpha_price",
    "SwapRuntimeApi.current_alpha_price_all",
    "SwapRuntimeApi.sim_swap_tao_for_alpha",
    "SwapRuntimeApi.sim_swap_alpha_for_tao",
}
CHANGED_IN_493 = {
    "calls": {
        "AdminUtils.sudo_set_max_timelocked_commits_per_hotkey",
        "SubtensorModule.set_gamma_deposit_spender",
        "SubtensorModule.mint_gamma",
        "SubtensorModule.mint_gamma_with_stake",
        "SubtensorModule.set_service",
        "SubtensorModule.spend_gamma",
    },
    "events": {
        "SubtensorModule.MaxTimelockedCommitsPerHotkeySet",
        "SubtensorModule.GammaEmissionMinted",
        "SubtensorModule.GammaMinted",
        "SubtensorModule.GammaSpent",
        "SubtensorModule.ServiceSet",
    },
    "storage": {"SubtensorModule.GammaSpent", "SubtensorModule.MaxTimelockedCommitsPerHotkey"},
    "constants": set(),
    "errors": {"SubtensorModule.ServiceDoesNotExist"},
    "pallets": set(),
    "runtime_apis": {"GammaRuntimeApi.get_gamma_deposit", "GammaRuntimeApi.get_gamma_deposits_for_coldkey"},
}
CHANGED_IN_494 = {
    "calls": {
        "AdminUtils.sudo_set_basket_trade_max_slippage_bps",
        "AdminUtils.sudo_set_basket_trade_price_reference",
        "AdminUtils.sudo_set_basket_trade_refill_blocks",
        "AdminUtils.sudo_set_commit_burn_enabled",
        "AdminUtils.sudo_set_commit_burn_half_life",
        "AdminUtils.sudo_set_commit_burn_increase_mult",
        "AdminUtils.sudo_set_commit_burn_max",
        "AdminUtils.sudo_set_commit_burn_min",
        "AdminUtils.sudo_set_subnet_emission_weights_rate_limit",
        "Commitments.set_commitment_to",
        "SubtensorModule.commit_mechanism_weights_for",
        "SubtensorModule.commit_timelocked_mechanism_weights_for",
        "SubtensorModule.reveal_mechanism_weights_for",
        "SubtensorModule.set_mech_weight_delegate",
        "SubtensorModule.set_mechanism_weights_for",
    },
    "events": {
        "AdminUtils.BasketTradeMaxSlippageBpsSet",
        "AdminUtils.BasketTradePriceReferenceSet",
        "AdminUtils.BasketTradeRefillBlocksSet",
        "AdminUtils.CommitBurnConfigSet",
        "AdminUtils.SubnetEmissionWeightsRateLimitSet",
        "Commitments.ChannelCommitmentRevealed",
        "Commitments.CommitmentBurned",
        "SubtensorModule.MechWeightDelegateSet",
    },
    "storage": {
        "Commitments.ChannelCommitmentOf",
        "Commitments.ChannelLastCommitment",
        "Commitments.ChannelMechanismConfigPurgeCursor",
        "Commitments.ChannelMechanismPurgeQueue",
        "Commitments.ChannelMechanismRowsDrained",
        "Commitments.ChannelMechanismTargetsOf",
        "Commitments.ChannelNetuidPurgeMechanism",
        "Commitments.ChannelNeuronPurgeQueue",
        "Commitments.ChannelPurgePending",
        "Commitments.ChannelReservePayerOf",
        "Commitments.ChannelRevealedCommitments",
        "Commitments.ChannelSwapOrigins",
        "Commitments.ChannelSwapPendingHotkeys",
        "Commitments.ChannelTargetsOf",
        "Commitments.ChannelTimelockRevealCursor",
        "Commitments.ChannelTimelockedIndex",
        "Commitments.ChannelUsedSpaceOf",
        "Commitments.CommitBurnConfig",
        "Commitments.CommitBurnSequence",
        "SubtensorModule.BasketTradeMaxSlippageBps",
        "SubtensorModule.BasketTradePriceReferenceMode",
        "SubtensorModule.BasketTradeRefillBlocks",
        "SubtensorModule.MechWeightDelegate",
        "SubtensorModule.MechWeightDelegateMechanismMoves",
        "SubtensorModule.MechWeightDelegateMoveOrigins",
        "SubtensorModule.MechWeightDelegateMoveQueue",
        "SubtensorModule.MechWeightDelegatePurgeQueue",
        "SubtensorModule.MechWeightDelegateRetirementQueue",
        "SubtensorModule.MechWeightDelegateTargets",
        "SubtensorModule.SubnetEmissionWeightsRateLimit",
    },
    "constants": set(),
    "errors": {
        "Commitments.AccountNotAuthorized",
        "Commitments.BurnPriceLimitExceeded",
        "Commitments.ChannelMigrationPending",
        "Commitments.FreeCommitmentDisabled",
        "Commitments.MechanismDoesNotExist",
        "SubtensorModule.NotMechWeightDelegate",
    },
    "pallets": set(),
    "runtime_apis": {
        "SubnetRegistrationRuntimeApi.get_channel_commitment",
        "SubnetRegistrationRuntimeApi.get_commit_burn",
        "SubnetRegistrationRuntimeApi.get_mech_weight_delegate",
    },
}
CHANGED_IN_495 = {
    "calls": set(),
    "events": set(),
    "storage": {"SubtensorModule.BasketRowsCountedAt", "SubtensorModule.BasketRowsOpenedAt"},
    "constants": set(),
    "errors": {"SubtensorModule.TooManyWeightsForNullMechanism"},
    "pallets": set(),
    "runtime_apis": set(),
}


def _boundary(height: int) -> dict:
    return json.loads((TRANSITIONS / f"{height}.json").read_text(encoding="utf-8"))


def _metadata(spec: int) -> dict:
    return json.loads((CHAIN / "metadata" / f"spec-{spec}.json").read_text(encoding="utf-8"))["digests"]


class Replay:
    """Serves captured boundary blocks. The head always reports 493."""

    def __init__(self, runtime: dict[int, dict] | None = None) -> None:
        self.docs = {height: _boundary(height) for height in EXECUTED_BY}
        self.runtime_values = runtime or {}
        self.reads: list[tuple[str, int]] = []

    async def spec_version(self) -> int:
        return 493

    async def executing_spec(self, height: int) -> RuntimeLabel:
        self.reads.append(("executing_spec", height))
        return parse_last_runtime_upgrade(self.runtime_values.get(height, self.docs[height]["last_runtime_upgrade"]))

    async def block(self, height: int) -> dict:
        self.reads.append(("block", height))
        return copy.deepcopy(self.docs[height]["block"])

    async def events(self, height: int) -> list:
        self.reads.append(("events", height))
        return copy.deepcopy(self.docs[height]["events"])

    async def runtime(self, api: str, method: str, params, height: int):
        if (api, method) in {("SubnetInfoRuntimeApi", "get_all_dynamic_info"), ("SwapRuntimeApi", "current_alpha_price_all")}:
            return []
        raise AssertionError((api, method))

    async def map(self, pallet: str, item: str, height: int) -> list:
        return []

    async def storage(self, pallet: str, item: str, keys: list, height: int):
        raise AssertionError((pallet, item))


def _assemble(height: int, reader: Replay | None = None):
    return asyncio.run(assemble(reader or Replay(), Header(height, "", None)))


def test_registry_lists_each_spec_with_its_fixtures_and_formulas() -> None:
    assert SUPPORTED_SPECS == frozenset(PROFILES) == {491, 492, 493, 494, 495}
    for spec, profile in PROFILES.items():
        assert profile.spec_name == SPEC_NAME
        assert (project_root() / profile.fixtures).is_dir()
        assert (project_root() / profile.metadata).is_file()
        assert TRADE_VERSIONS[spec] == profile.stake_formula == f"stake-event-spec{spec}-v1"
        assert FLOW_VERSIONS[spec] == profile.flow_formula == f"capital-flow-spec{spec}-v1"
    require_supported(494)
    require_supported(495)
    with pytest.raises(RuntimeUnsupported, match="496"):
        require_supported(496)
    with pytest.raises(RuntimeUnsupported, match="None"):
        runtime_profile(None)
    with pytest.raises(RuntimeUnsupported, match="spec name"):
        runtime_profile(493, "other-runtime")


def test_boundary_fixtures_record_the_runtime_that_executed_each_block() -> None:
    for height, spec in EXECUTED_BY.items():
        doc = _boundary(height)
        assert doc["height"] == height == doc["block"]["number"]
        assert parse_last_runtime_upgrade(doc["last_runtime_upgrade"]) == RuntimeLabel(spec, SPEC_NAME)
        code_updated = [e for e in doc["events"] if e["module_id"] == "System" and e["event_id"] == "CodeUpdated"]
        if height in CODE_UPDATED:
            assert len(code_updated) == 1
            assert doc["post_state_runtime"]["specVersion"] == CODE_UPDATED[height][1]
        else:
            assert code_updated == []
            assert doc["post_state_runtime"]["specVersion"] == spec
        assert doc["post_state_runtime"]["specName"] == SPEC_NAME
        assert doc["post_state_runtime"]["transactionVersion"] == 1
    assert _boundary(9_542_321)["block"]["parentHash"] == _boundary(9_542_320)["block"]["hash"]
    assert _boundary(9_549_413)["block"]["parentHash"] == _boundary(9_549_412)["block"]["hash"]


def test_last_runtime_upgrade_must_name_a_spec_and_runtime() -> None:
    for value in (None, {}, {"spec_version": 493}, {"spec_name": SPEC_NAME}, [493]):
        with pytest.raises(ParseError):
            parse_last_runtime_upgrade(value)


def test_metadata_is_unchanged_for_every_item_btis_reads() -> None:
    digests = {spec: _metadata(spec) for spec in SUPPORTED_SPECS}
    for section, names in (("events", READ_EVENTS), ("storage", READ_STORAGE), ("runtime_apis", READ_APIS)):
        for name in names:
            values = {digests[spec][section].get(name) for spec in SUPPORTED_SPECS}
            assert len(values) == 1 and None not in values, (section, name)


def test_metadata_differences_match_the_compatibility_review() -> None:
    old, middle, new = _metadata(491), _metadata(492), _metadata(493)
    assert old == middle
    for section, expected in CHANGED_IN_493.items():
        a, b = middle[section], new[section]
        changed = (set(a) ^ set(b)) | {key for key in set(a) & set(b) if a[key] != b[key]}
        assert changed == expected, section


def test_spec_494_adds_only_the_reviewed_commitment_and_basket_items() -> None:
    previous, current = _metadata(493), _metadata(494)
    for section, expected in CHANGED_IN_494.items():
        a, b = previous[section], current[section]
        changed = (set(a) ^ set(b)) | {key for key in set(a) & set(b) if a[key] != b[key]}
        assert changed == expected, section
    for section, names in (("events", READ_EVENTS), ("storage", READ_STORAGE), ("runtime_apis", READ_APIS)):
        assert CHANGED_IN_494[section].isdisjoint(names)
        assert all(previous[section][name] == current[section][name] for name in names)


def test_spec_495_adds_only_the_reviewed_basket_row_items() -> None:
    previous, current = _metadata(494), _metadata(495)
    for section, expected in CHANGED_IN_495.items():
        a, b = previous[section], current[section]
        changed = (set(a) ^ set(b)) | {key for key in set(a) & set(b) if a[key] != b[key]}
        assert changed == expected, section
    for section, names in (("events", READ_EVENTS), ("storage", READ_STORAGE), ("runtime_apis", READ_APIS)):
        assert CHANGED_IN_495[section].isdisjoint(names)
        assert all(previous[section][name] == current[section][name] for name in names)


def test_blocks_are_labeled_with_the_runtime_that_executed_them() -> None:
    for height, spec in EXECUTED_BY.items():
        bundle = _assemble(height)
        assert bundle.spec_version == spec, height
        assert bundle.spec_name == SPEC_NAME
        assert bundle.block_hash == _boundary(height)["block"]["hash"]


def test_an_unsupported_runtime_is_rejected_before_any_block_read() -> None:
    reader = Replay(runtime={9_549_413: {"spec_version": 496, "spec_name": SPEC_NAME}})
    with pytest.raises(RuntimeUnsupported, match="block 9549413: spec 496"):
        _assemble(9_549_413, reader)
    assert reader.reads == [("executing_spec", 9_549_413)]
    renamed = Replay(runtime={9_549_413: {"spec_version": 493, "spec_name": "other-runtime"}})
    with pytest.raises(RuntimeUnsupported, match="spec name"):
        _assemble(9_549_413, renamed)
    unreadable = Replay(runtime={9_549_413: {"spec_name": SPEC_NAME}})
    with pytest.raises(ParseError):
        _assemble(9_549_413, unreadable)


def test_each_spec_gets_its_own_formula_version() -> None:
    seen = {}
    for height, spec in EXECUTED_BY.items():
        for event in _boundary(height)["events"]:
            if event["module_id"] == "SubtensorModule" and event["event_id"] in ("StakeAdded", "StakeRemoved"):
                trade = classify_stake(event["event_id"], event["attributes"], market_kind="alpha_amm", spec_version=spec)
                seen.setdefault(spec, set()).add(trade.formula_version)
    for spec in SUPPORTED_SPECS:
        sample = json.loads((CHAIN / f"spec-{spec}" / "stake_added.json").read_text(encoding="utf-8"))["sample"]
        trade = classify_stake("StakeAdded", sample, market_kind="alpha_amm", spec_version=spec)
        seen.setdefault(spec, set()).add(trade.formula_version)
    assert seen == {spec: {f"stake-event-spec{spec}-v1"} for spec in (491, 492, 493, 494, 495)}
    with pytest.raises(ValueError, match="496"):
        classify_stake("StakeAdded", sample, market_kind="alpha_amm", spec_version=496)


def _database_url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    name = make_url(url).database
    if not name or not name.endswith("_test"):
        pytest.fail(f"database name must end with _test, got {name!r}")
    return url


def _engine():
    url = _database_url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    return create_engine(url, poolclass=NullPool)


def _clear_heights(connection, first: int, last: int) -> None:
    """Remove stored rows at the boundary heights only, so a running collector is not blocked."""
    connection.exec_driver_sql(
        "DELETE FROM btis.runtime_upgrades WHERE code_updated_block BETWEEN %s AND %s OR first_block BETWEEN %s AND %s",
        (first, last + 1, first, last + 1),
    )
    for table in BLOCK_CHILDREN:
        if table != "runtime_upgrades":
            connection.exec_driver_sql(f"DELETE FROM btis.{table} WHERE block_number BETWEEN %s AND %s", (first, last))


def _upgrades(session: Session) -> list[tuple]:
    rows = session.scalars(
        select(RuntimeUpgrade)
        .where(RuntimeUpgrade.code_updated_block.in_(list(CODE_UPDATED)))
        .order_by(RuntimeUpgrade.code_updated_block)
    ).all()
    return [(r.code_updated_block, r.first_block, r.from_spec, r.to_spec, r.spec_name, r.source) for r in rows]


def _stage(session: Session, heights) -> None:
    for height in heights:
        assert stage_block(session, _assemble(height), source="backfill", stream=STREAM) == "staged"


def test_staging_both_boundaries_records_two_upgrades_and_the_executing_labels() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            _clear_heights(connection, 9_542_319, 9_542_323)
            _clear_heights(connection, 9_549_410, 9_549_414)
            session = Session(bind=connection)
            _stage(session, EXECUTED_BY)
            labels = {
                row.block_number: row.spec_version
                for row in session.scalars(select(Block).where(Block.block_number.in_(list(EXECUTED_BY))))
            }
            assert labels == EXECUTED_BY
            assert _upgrades(session) == [
                (9_542_321, 9_542_322, 491, 492, SPEC_NAME, "backfill"),
                (9_549_412, 9_549_413, 492, 493, SPEC_NAME, "backfill"),
            ]
            assert stage_block(session, _assemble(9_549_413), source="backfill", stream=STREAM) == "duplicate"
            assert len(_upgrades(session)) == 2
            session.close()
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_backward_backfill_closes_the_upgrade_when_the_code_block_arrives() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            _clear_heights(connection, 9_542_319, 9_542_323)
            session = Session(bind=connection)
            _stage(session, [9_542_322])
            assert session.scalars(select(RuntimeUpgrade).where(RuntimeUpgrade.first_block == 9_542_322)).all() == []
            _stage(session, [9_542_321, 9_542_320])
            assert _upgrades(session) == [(9_542_321, 9_542_322, 491, 492, SPEC_NAME, "backfill")]
            session.close()
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_rejected_runtime_writes_a_health_sample_and_no_block() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            _clear_heights(connection, 9_549_410, 9_549_414)
            session = Session(bind=connection)
            _stage(session, [9_549_411, 9_549_412])
            reader = Replay(runtime={9_549_413: {"spec_version": 496, "spec_name": SPEC_NAME}})
            with pytest.raises(RuntimeUnsupported) as caught:
                _assemble(9_549_413, reader)
            sample = record_unsupported(session, caught.value, process=STREAM)
            assert session.get(Block, 9_549_413) is None
            assert sample.last_error.startswith("RuntimeUnsupported: block 9549413: spec 496")
            stored = session.scalars(select(SystemHealth).where(SystemHealth.process == STREAM)).all()
            assert [row.last_error for row in stored] == [sample.last_error]
            assert (9_549_412, None, 492, None, SPEC_NAME, "backfill") in _upgrades(session)
            session.close()
            transaction.rollback()
    finally:
        engine.dispose()


def test_a_rewind_reopens_the_upgrade_above_the_kept_block() -> None:
    engine = _engine()
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            hide_committed(connection, blocks=True)
            session = Session(bind=connection)
            for height in (9_549_411, 9_549_412, 9_549_413):
                assert stage_block(session, _assemble(height), source="live") == "staged"
            assert _upgrades(session) == [(9_549_412, 9_549_413, 492, 493, SPEC_NAME, "live")]
            assert rewind_above(session, _boundary(9_549_412)["block"]["hash"]) == 9_549_412
            assert _upgrades(session) == [(9_549_412, None, 492, None, SPEC_NAME, "live")]
            assert checkpoint(session) == (9_549_412, _boundary(9_549_412)["block"]["hash"])
            assert rewind_above(session, _boundary(9_549_411)["block"]["hash"]) == 9_549_411
            assert _upgrades(session) == []
            session.close()
            transaction.rollback()
    finally:
        engine.dispose()
