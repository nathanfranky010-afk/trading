# Blockchain integration

Adapter: `app/blockchain`, implementing `ChainReader` and `MarketStateReader`. Library: `bittensor==11.3.0` only, until a later phase re-verifies a newer release. Network default: `finney`.

## Client lifecycle

```text
async with bittensor.Subtensor(
    network,
    fallback_endpoints=...,
    archive_endpoints=...,
    retry_forever=False,
) as client:
    ...
```

Awaiting `Subtensor` returns the async `Client`. A bare `Subtensor()` is the blocking facade and must not be used inside the asyncio workers. One worker owns one client. The module-level shared client used by `bt.set_weights` is not used.

`retry_forever` stays false in the service. Systemd restarts the process. An infinite reconnect inside the SDK would hide a dead process from the supervisor.

Default endpoints from the installed SDK:

| Role | URL |
| --- | --- |
| Primary `finney` | `wss://entrypoint-finney.opentensor.ai:443` |
| Fallback | `wss://lite.chain.opentensor.ai:443`, `wss://lite.sub.latent.to:443` |
| Archive retry | `wss://archive.chain.opentensor.ai:443`, `wss://archive.sub.latent.to:443` |

Configuration may replace these lists. An empty archive list is valid and means historical reads fail when the primary has pruned state. The health report shows the active lists with userinfo stripped from URLs.

## Reads

| Need | Call |
| --- | --- |
| Spec | `client.spec_version()` |
| Finalized height | `client.finalized_block()` |
| Head, for lag only | `client.block()` |
| Subscribe | `client.blocks(finalized=True)` → `chain_subscribeFinalizedHeads` |
| Header hash | `client.block_info(height).hash` or `block_hash` via query path. The subscription header does not include the hash |
| Timestamp | `BlockInfo.timestamp`, taken from the `Timestamp.set` inherent |
| Parent | header `parentHash` |
| Extrinsics | `BlockInfo.extrinsics`. Undecodable entries are `None` |
| Events | `client.query(System.Events)` at the block |
| Pinned bundle | `snapshot = await client.at(height)` and then queries on the snapshot |
| All current subnets | `client.subnets.all()`. This is tempo, burn, and `SubnetworkN` for rows in `NetworksAdded`. It is not the full metadata set |
| Identity | `client.subnets.subnet_identity(netuid)` → `SubnetIdentitiesV3` |
| Symbols | `client.subnets.token_symbols()` |
| Hyperparameters | `client.subnets.subnet_hyperparameters(netuid)` → `get_subnet_hyperparams_v3` |
| Dynamic pool | `client.runtime(SubnetInfoRuntimeApi.get_dynamic_info, [netuid])` |
| Spot | `client.runtime(SwapRuntimeApi.current_alpha_price, [netuid])` integer rao per alpha |
| All spots | `current_alpha_price_all`, persist integer `price` |
| Quote | `sim_swap_tao_for_alpha` / `sim_swap_alpha_for_tao` with rao integers |
| Stake positions | `StakeInfoRuntimeApi.get_stake_info_for_coldkey` for watched coldkeys |
| Free TAO | `client.balances.get(ss58)` |
| Registration block | `SubtensorModule.NetworkRegisteredAt` |
| Mechanism | `SubtensorModule.SubnetMechanism` |
| Reserves | `SubnetTAO`, `SubnetAlphaIn`, `SubnetAlphaOut` |
| Volume counter | `SubnetVolume` |
| Moving price | `SubnetMovingPrice`, also on dynamic info as I96F32 bits |
| Gamma price | `client.query(("SubtensorModule", "SubnetGammaPrice"), [netuid])` because the generated catalog omits it |
| Fee | `Swap.FeeRate` |
| Weights | `Swap.SwapBalancer` |
| Block emission | `SubtensorModule.BlockEmission` |

Generic `client.query((pallet, item), keys, block=height)` is the escape hatch for storage that the generated catalog lacks. The item name must be one that a live probe has shown exists for that `spec_version`. A `StorageFunctionNotFound` error is recorded and does not get replaced with a zero.

## Subscription and polling

The finalized subscription was observed delivering block 9,541,276 within the 25-second wait. The live loop prefers it.

Polling runs when the subscription raises or when no header arrives inside `3 * block_time` (36 seconds on the current 12-second chain). `block_time()` is read from the chain, not hardcoded, because local chains use 0.25-second slots and the SDK exposes `is_fast_blocks()` for that case. Production configuration targets Finney and rejects a fast-block runtime unless `BTIS_ALLOW_FAST_BLOCKS` is set.

## Success, failure, and batches

For each extrinsic index, the collector looks for `System.ExtrinsicSuccess` or `System.ExtrinsicFailed` with that `extrinsic_idx`. Block 9,541,273 had 11 extrinsics, 10 successes, and 1 failure.

Outer calls observed in that block include `Timestamp.set`, `MevShield.announce_next_key`, `Ethereum.transact`, `MevShield.submit_encrypted`, `Utility.batch_all`, `SubtensorModule.commit_timelocked_mechanism_weights`, and `SubtensorModule.set_mechanism_weights`.

Nested decoding walks `call_args` for `Utility.batch`, `Utility.batch_all`, `Utility.force_batch`, `Utility.as_derivative`, `Utility.if_else`, `Proxy.proxy`, and multisig wrappers, using the call builders' module and function names from the generated catalog. Market classification still follows events, because a nested call can be shielded or can fail inside a non-atomic batch.

`MevShield.submit_encrypted` stores the ciphertext length and the extrinsic hash. It does not store a decoded stake. `MevShield.EncryptedSubmitted` was observed. Execution of the inner call, when it happens, is a later ordinary event stream.

## Reorgs, gaps, and upgrades

Committed data is finalized-only. The checkpoint stores the last hash. The next block must have `parentHash` equal to that hash and a number one higher. Otherwise the gap filler requests each missing height. If the hash at an already stored height differs, the maintenance transaction removes rows above the last matching ancestor and resets analytics cursors that have passed it.

`spec_version()` is the head runtime. The SDK caches it for about a block and follows `state_getRuntimeVersion`. `SdkChainReader.connect` reports that head spec and stays open when it has no profile. `assemble` reads `System.LastRuntimeUpgrade` at the block and refuses that block when its own spec has no profile.

Each block is labeled with the runtime that executed it. `SdkChainReader.executing_spec(height)` reads `System.LastRuntimeUpgrade` at that height through `client.query`. The value at block N names the runtime that executed N. The block that holds `System.CodeUpdated` is still executed by the old runtime. `assemble` checks that spec and spec name against `app/blockchain/runtimes.py` before any other read for the block. Specs 491, 492, 493, 494, and 495 pass. Any other spec, or a missing value, stops the collector before the block is written, and the checkpoint stays on the last stored block. A rejection also writes one `system_health` sample whose `last_error` names the block and spec.

The SDK decodes events and extrinsics with the metadata of the executing runtime (`codec_at(block_hash)`), so a boundary block is decoded by the runtime that produced it. `btis.runtime_upgrades` records each `CodeUpdated` block and the first block of the next runtime. The comparison and the captured fixtures are in [RUNTIME_COMPATIBILITY.md](RUNTIME_COMPATIBILITY.md).

## Historical reads

`client.query(..., block=height)` and `client.block_info(height)` are the backfill primitives. Verified heights are listed in [DATA_SOURCES.md](DATA_SOURCES.md). Block 1,000 proves that a present block body can still lack later storage items. The backfill classifies that as `runtime_unsupported` for pool datasets and still stores the block header when the block job is the one running.

Pre-dTAO alpha history is not reconstructed. The emissions documentation dates the dTAO upgrade to block 4,920,351 (2025-02-13). A state read at that exact block returned a `SubnetTAO` value, which is the earliest verified pool sample.

## Quoting and integer safety

`quote_stake(1, 1)` returned a `SwapQuote` whose display form was `τ0.999496453` in and `τ0.000503547` fee. That fee matches `1e9 * 33 / 65535` rao. Persistence uses `.rao` on `Balance`, or the runtime integers directly. Display strings are logs only.

`alpha_price` for netuid 1 returned both `tao_per_alpha` float `0.005941902` and `price_rao` `5941902`. The integer is stored.

## Deliberately unused write APIs

The adapter module must not import `bittensor.intents` execution helpers into the worker path. `plan`, `execute`, `submit_call`, `submit_shielded`, `prepare_call`, and `submit_signature` exist on `Client` and stay unused. Tests are forbidden from broadcasting. A lint in Phase 04 fails the build if `app/blockchain` references those methods.

## Runtime compatibility tests

Phase 04 ships a fixture directory `tests/fixtures/chain/spec-491/` containing redacted JSON for:

- one finalized header, block, and event list
- dynamic info for netuid 0 and netuid 1
- one `StakeAdded`, one `StakeRemoved`, one `Balances.Transfer`, one `StakeAndHotkeyTransferred`
- one `TransactionFeePaid`
- `SubnetGammaPrice` bits
- the `StorageFunctionNotFound` payload shape for a missing item

Parsers are golden-tested against those files. Spec 492 added `tests/fixtures/chain/spec-492/` after the metadata comparison in [RUNTIME_COMPATIBILITY.md](RUNTIME_COMPATIBILITY.md). A later spec still needs its own directory before it enters `SUPPORTED_SPECS`.
