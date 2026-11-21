# Multi-runtime compatibility — diagnostic audit

Status: approved on 2026-11-21 and implemented (section 5), with `btis.runtime_upgrades` and without relabeling the three `btis_test` blocks. See `docs/RUNTIME_COMPATIBILITY.md`.

Date: 2026-11-21 (UTC). Read-only. No application code changed during the audit. No extrinsic was signed or submitted. Sources: the repository, the installed SDK `bittensor` 11.3.0, and the Finney archive endpoint `wss://archive.chain.opentensor.ai:443`.

## 1. Current parser

| Part | File | Behavior today |
| --- | --- | --- |
| Registry | `app/blockchain/spec_gate.py` | `SUPPORTED_SPECS = {491, 492, 493}`. `require_supported` raises `RuntimeUnsupported` for any other spec |
| Connect gate | `app/blockchain/sdk.py` `connect` | Checks the **head** spec once, at connect |
| Spec read | `SdkChainReader.spec_version()` | `client.spec_version()`, the head runtime (cached for about 12 s). It takes no block argument |
| Event and extrinsic decoding | SDK `codec_at(block_hash)` | The SDK decodes each block with the metadata of the runtime that executed it (`state_getRuntimeVersion` at the parent hash). BTIS does not pick a decoder |
| Raw rows | `app/collectors/blocks/decode.py` | Decoded events (attributes JSON and `attribute_shape`), extrinsics (`call_json` and `decode_status`), and the block hash, parent, state root, and extrinsics root |
| Block label | `assemble` in `app/collectors/blocks/service.py` | `blocks.spec_version = reader.spec_version()`, the head spec when the block was collected |
| Stake decoder | `app/blockchain/parse.py` | One 6-field tuple decoder (`parse_stake_added`, `parse_stake_removed`) for all three specs |
| Formula selection | `app/processing/trades.py`, `flows.py` | `FORMULA_VERSIONS[blocks.spec_version]`: `stake-event-spec49X-v1`, `capital-flow-spec49X-v1` |
| Downstream gate | `app/analytics/pipeline.py` | Stops at the first block whose stored label is NULL or outside `SUPPORTED_SPECS` |
| Fixtures | `tests/fixtures/chain/spec-491/`, `spec-492/`, `spec-493/` | Captured Finney values. Golden tests in `test_chain_parse.py`, `test_chain_parse_492.py`, `test_chain_parse_493.py` |

## 2. Upgrade boundaries (archive, read-only)

| Block | `state_getRuntimeVersion` (post-state) | SDK codec (executing runtime) | `System.LastRuntimeUpgrade` at the block | System event |
| --- | --- | --- | --- | --- |
| 9,542,320 | 491 | 491 | 491 | |
| 9,542,321 | 492 | 491 | 491 | `CodeUpdated` |
| 9,542,322 | 492 | 492 | 492 | |
| 9,549,411 | 492 | 492 | 492 | |
| 9,549,412 | 493 | 492 | 492 | `CodeUpdated` |
| 9,549,413 | 493 | 493 | 493 | |

The block that holds `CodeUpdated` is still executed by the old runtime. `System.LastRuntimeUpgrade` read at block N equals the runtime that executed N at both boundaries. It is a storage read already listed in `docs/DATA_SOURCES.md`, so it needs no new RPC method. The spec name `node-subtensor` and transaction version 1 do not change.

## 3. Metadata comparison

V15 metadata was loaded at blocks 9,542,121 (spec 491), 9,542,322 (492), and 9,549,413 (493). Calls, events, and runtime API inputs and outputs were compared by fully resolved type shape, not by type id. Storage was compared by value type name.

| Section | 491 → 492 | 492 → 493 |
| --- | --- | --- |
| Pallets (29) | identical | identical |
| Calls (350) | identical | +`AdminUtils.sudo_set_max_timelocked_commits_per_hotkey`, −`SubtensorModule.set_gamma_deposit_spender`, changed `mint_gamma`, `mint_gamma_with_stake`, `set_service`, `spend_gamma` |
| Events (334) | identical | +`MaxTimelockedCommitsPerHotkeySet`, changed `GammaEmissionMinted`, `GammaMinted`, `GammaSpent`, `ServiceSet` |
| Storage (437) | identical | +`GammaSpent`, +`MaxTimelockedCommitsPerHotkey` |
| Constants (142) | identical | identical |
| Errors (464) | identical | +`ServiceDoesNotExist` |
| Runtime APIs (129) | identical | changed `GammaRuntimeApi.get_gamma_deposit`, `get_gamma_deposits_for_coldkey` |

BTIS reads none of the changed items. The stake, transfer, and fee events, `SubnetGammaPrice`, `Swap`, `System`, `Balances`, `TransactionPayment`, and the Swap, SubnetInfo, and StakeInfo runtime APIs are the same in all three specs. A version-specific decoding adapter is therefore not needed for any record BTIS normalizes. Behavior that metadata cannot show, such as fees, is covered by the captured fee-identity checks for each spec.

Gaps in the comparison: storage key types are not in the SDK's IR, so storage was compared by value type name only. Gamma events are stored raw and are not normalized, so their changed fields change no BTIS row.

## 4. Requirement status

| # | Requirement | Status | Gap |
| --- | --- | --- | --- |
| 1 | Inspect the 491 parser | Done | |
| 2 | Compare metadata for 491, 492, 493 | Done (section 3) | The earlier 491 → 492 review covered only five pallets. The full diff above supersedes it. No metadata digest is checked into the repository |
| 3 | Identify changes | Done (section 3) | |
| 4 | Version-specific adapters | Not needed for normalized records | The registry is a set, not a spec-to-adapter map, so the choice is implicit |
| 5 | Preserve 491 decoding | Met | `test_chain_parse.py` is unchanged |
| 6 | Fixtures for 492 and 493 | Met | No fixture covers a boundary block |
| 7 | Detect upgrades automatically | **Missing** | The spec is checked only at connect. `CodeUpdated` is stored as a raw event and nothing acts on it |
| 8 | Correct parser per block | **Partly met** | The SDK decodes per block correctly. The stored label is the head spec at collection time. Blocks 9,549,410–9,549,412 in `btis_test` are labeled 493 and were executed by 492. A backfill across the 491 → 492 boundary would label every block with the head spec |
| 9 | Normalize into the existing schema | Met | Formula selection follows the label, so the label must be right |
| 10 | Raw records and provenance | **Partly met** | Decoded raw rows are kept. There is no record of the executing spec separate from the label, no record of upgrades, and no raw SCALE bytes |
| 11 | Reject unknown specs | **Partly met** | Rejected at connect. After a mid-run upgrade to an unknown spec, the collector keeps storing blocks (334 were stored this way at 493). Only analytics stops |
| 12 | Transition tests | **Missing** | No test crosses 491 → 492 or 492 → 493 |
| 13 | Integrity and safety | Met | Read-only. The last spec-related DB tests (`test_btas_pipeline`, the first `test_btbs_runner` test) collided with the running collector and must be rerun after collection |
| 14 | Documentation | Partly met | `BLOCKCHAIN_INTEGRATION.md` still says "Specs 491 and 492 pass" |

Spec 493 is already in `SUPPORTED_SPECS` (added on 2026-11-20 with its fixtures and golden tests, which pass). Its DB-backed tests still need a clean rerun.

## 5. Proposed implementation

1. **Spec registry.** `app/blockchain/runtimes.py` maps each spec to a `RuntimeProfile`: the stake decoder, the formula versions, the fixture directory, and the metadata digest. `SUPPORTED_SPECS`, `trades.FORMULA_VERSIONS`, and `flows.FORMULA_VERSIONS` derive from it. All three specs share the tuple decoder, because the metadata is the same for every record BTIS reads.
2. **Executing spec per block.** `SdkChainReader.executing_spec(height)` reads `System.LastRuntimeUpgrade` at the height through the existing `storage` call. `assemble` labels each block with it instead of the head spec. A NULL or unreadable value stops the block.
3. **Reject before storing.** `assemble` calls `require_supported` on the executing spec for the live block and every gap block. An unsupported block raises `RuntimeUnsupported`, nothing is written, and the checkpoint stays on the last supported block.
4. **Upgrade detection.** When a stored block holds `System.CodeUpdated`, or the executing spec differs from the previous block's, record the upgrade: the `CodeUpdated` block, the first block of the new runtime, the old and new spec, and the spec name. The proposed store is a new table `btis.runtime_upgrades` (migration `0010`). Health reports the upgrade, and an unsupported next spec stops the collector.
5. **Metadata digests.** `tests/fixtures/chain/metadata/spec-491.json`, `492`, and `493` hold one SHA-256 per call, event, storage item, constant, error, and runtime API shape (a few hundred KB in total, not the 900 KB dumps). A test checks that the BTIS-read items have equal digests across the supported specs.
6. **Transition fixtures.** Captured read-only from blocks 9,542,320–9,542,322 and 9,549,411–9,549,413: the header, the System events, `LastRuntimeUpgrade`, and the post-state spec.
7. **Tests.**
   - Labels follow the executing runtime across both boundaries, including the `CodeUpdated` block.
   - One upgrade row is recorded per boundary.
   - A mid-stream upgrade to 494 writes nothing and keeps the checkpoint.
   - A range that mixes 491, 492, and 493 gets the right formula version for each block.
   - A NULL executing spec stops the block.
   - The spec 491 golden tests are unchanged.
8. **Data fix (needs approval).** Relabel `btis_test` blocks 9,549,410–9,549,412 from 493 to 492, using the archive values above. No derived rows exist for them yet.
9. **Docs.** `RUNTIME_COMPATIBILITY.md` (the full three-spec diff and both boundaries), `BLOCKCHAIN_INTEGRATION.md`, `KNOWN_LIMITATIONS.md` (remove the collector label limitation), and `PROGRESS.md`.

The running backfill and live collection keep the current code until the run ends or a restart is approved. Every block it stores now is executed by spec 493 and labeled 493.

## 6. Out of scope unless approved

- Raw SCALE bytes. Storing them would need a raw storage or block read that is not in `BLOCKCHAIN_INTEGRATION.md`. The proposal keeps the decoded raw rows and adds the executing-spec provenance.
- Production `btis`. Its 208 blocks (9,541,914–9,542,121) are all before the 491 → 492 boundary, so their 491 label is correct.
