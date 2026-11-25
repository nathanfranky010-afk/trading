# Runtime compatibility

## Specs 491, 492, and 493 — 2026-11-21

The audit is in [RUNTIME_DIAGNOSTIC.md](RUNTIME_DIAGNOSTIC.md). Read-only, from `wss://archive.chain.opentensor.ai:443` with SDK 11.3.0.

### Boundaries

| Upgrade | `System.CodeUpdated` block (old runtime executes it) | First block of the new runtime |
| --- | --- | --- |
| 491 → 492 | 9,542,321 | 9,542,322 |
| 492 → 493 | 9,549,412 | 9,549,413 |

At all six blocks around the boundaries, `System.LastRuntimeUpgrade` read at block N equals the runtime that the SDK codec uses to decode N. `state_getRuntimeVersion` at the `CodeUpdated` block already reports the new spec, so it is not used as a block label. The spec name `node-subtensor` and transaction version 1 do not change.

### Metadata

V15 metadata at 9,542,121 (491), 9,542,322 (492), and 9,549,413 (493) was compared across all 29 pallets: calls, events, and runtime API inputs and outputs by fully resolved type shape, and storage by value type name, plus constants and errors.

- 491 → 492: no difference in any section.
- 492 → 493: only the gamma, service, and timelock items listed under "Spec 493 review" below.

`tests/fixtures/chain/metadata/spec-49X.json` holds a digest per item. `tests/test_runtime_transitions.py` checks that the events, storage, and runtime APIs BTIS reads have the same digest in every supported spec, and that the 492 → 493 and 493 → 494 differences are exactly the reviewed lists.

## Spec 494 — 2026-11-23

The live head at block 9,572,949 is spec 494, spec name `node-subtensor`. The digest file is `tests/fixtures/chain/metadata/spec-494.json`, from the entrypoint with SDK 11.3.0. The upgrade block that introduced 494 was not located.

The events, storage, and runtime APIs BTIS reads have the same digest as spec 493. StakeAdded at block 9,572,955 is still a 6-field tuple, so 494 uses the same decoder. The new metadata is commitment and basket-trade calls, events, storage, errors, and three `SubnetRegistrationRuntimeApi` methods. BTIS does not read those items.

## Spec 495 — 2026-11-24

The live head at block 9,580,481 is spec 495, spec name `node-subtensor`. The digest file is `tests/fixtures/chain/metadata/spec-495.json`, from the entrypoint with SDK 11.3.0. The upgrade block that introduced 495 was not located.

The events, storage, and runtime APIs BTIS reads have the same digest as spec 494. StakeAdded at block 9,580,476 is still a 6-field tuple. The new metadata is `SubtensorModule.BasketRowsCountedAt`, `SubtensorModule.BasketRowsOpenedAt`, and the error `SubtensorModule.TooManyWeightsForNullMechanism`. BTIS does not read those items. Spec 496 has no profile.

### Implementation

- `app/blockchain/runtimes.py` is the registry. Each spec has a `RuntimeProfile` with its stake decoders, formula versions, fixture directory, and metadata digest. `SUPPORTED_SPECS` and the trade and flow formula maps derive from it. Specs 491 through 495 share the 6-field tuple decoder, because the metadata is the same for every record BTIS decodes.
- Each block is labeled from `System.LastRuntimeUpgrade` at that block (`SdkChainReader.executing_spec`). An unknown spec or spec name stops the block before any other read.
- `btis.runtime_upgrades` (migration `0010_runtime_upgrades`) records each `CodeUpdated` block and the first block of the next runtime. `/collection/status` lists the rows.
- Fixtures for the six boundary blocks are in `tests/fixtures/chain/transitions/`, captured through `SdkChainReader`. In the two `CodeUpdated` blocks, the runtime WASM argument (about 2.9 MB) is replaced by `{"elided_hex": {"bytes", "sha256"}}`. Everything else is as decoded.

Read-only Finney session on 2026-11-20. SDK `bittensor` 11.3.0. No extrinsic was submitted. `sim_swap_*` was not called. Production collection was not started.

## Metadata

`state_getRuntimeVersion` at block 9,542,121 returned spec **491**, transaction version 1, spec name `node-subtensor`. The finalized head during the capture, block 9,544,583, returned spec **492**, transaction version 1, and the same spec name.

The SDK codec loaded V15 metadata at both block hashes. Compared for `SubtensorModule`, `Swap`, `Balances`, `System`, and `TransactionPayment`:

- No pallet was added or removed between the two metadata documents.
- Call, storage, and error names on those five pallets were the same.
- `SwapRuntimeApi`, `SubnetInfoRuntimeApi`, and `StakeInfoRuntimeApi` method maps were the same.
- `StakeAdded` and `StakeRemoved` stayed a 6-field tuple: two `AccountId32` values, `TaoBalance`, `AlphaBalance`, `NetUid`, and `u64`.
- `StakeAndHotkeyTransferred` kept the same seven named fields.
- `Balances.Transfer` and `TransactionPayment.TransactionFeePaid` kept the same fields.
- Focused storage types, including `SubnetTAO`, `SubnetAlphaIn`, `SubnetAlphaOut`, `SubnetVolume`, `SubnetMovingPrice`, `SubnetGammaPrice`, `Swap.FeeRate`, and `Swap.SwapBalancer`, were the same.

The existing tuple parser decodes that shape. A dedicated spec 492 event decoder was not required. Spec 493 and any later spec stay outside `SUPPORTED_SPECS` until their own metadata comparison and fixture suite pass.

## Captured events

Fixtures are in `tests/fixtures/chain/spec-492/`. They are the decoded chain values, not constructed samples.

| Record | Block | Check |
| --- | --- | --- |
| `StakeAdded` | 9,544,583 | netuid 80, gross 2,000,000,000 rao, `Swap.FeeRate` 33, fee 1,007,095 |
| `StakeRemoved` | 9,544,579 | netuid 119, alpha gross 5,013,460,930,433 rao, fee rate 33, fee 2,524,516,833 |
| `StakeAndHotkeyTransferred` | 9,544,576 | origin and destination netuid 47 |
| `Balances.Transfer` | 9,544,583 | keys `from`, `to`, `amount` |
| `TransactionFeePaid` | 9,544,583 | keys `who`, `actual_fee`, `tip`; actual fee 113,308 |
| Header | 9,544,583 | hash and parent hash stored in `header.json` |
| `SubnetGammaPrice` netuid 1 | 9,544,583 | bits 108,275,622,761,905,206 |
| `SubnetGammaIn` | 9,544,583 | `StorageFunctionNotFound` |

Both stake fees match `(gross * 33) // 65535`. That is the observation for these two events. It does not add a spec 492 backtest execution model. `app/backtesting` still settles only spec 491.

## Spec 493 review — 2026-11-20

Read-only review after Finney upgraded during the `btis_test` collection. No extrinsic was submitted, and no application code changed.

### Upgrade boundary

- Block 9,549,412 holds `System.CodeUpdated`. It was executed by spec 492, and its post-state reports spec 493.
- Block 9,549,413 is the first block executed by spec 493. `state_getRuntimeVersion` reports 492 through 9,549,411 and 493 from 9,549,412.
- Spec name `node-subtensor` and transaction version 1 are unchanged.

### Metadata, 9,549,411 (spec 492) against 9,549,413 (spec 493)

- No pallet was added or removed. `Swap`, `Balances`, `System`, and `TransactionPayment` have identical calls, errors, storage, and constants.
- `StakeAdded`, `StakeRemoved`, `StakeAndHotkeyTransferred`, `Balances.Transfer`, and `TransactionFeePaid` have the same fields and types.
- `SwapRuntimeApi`, `SubnetInfoRuntimeApi`, and `StakeInfoRuntimeApi` have the same methods and signatures.
- Changes are confined to features BTIS does not read:
  - `SubtensorModule` changed `mint_gamma`, `mint_gamma_with_stake`, `set_service`, and `spend_gamma`, removed `set_gamma_deposit_spender`, and added error `ServiceDoesNotExist` and storage `GammaSpent` and `MaxTimelockedCommitsPerHotkey`.
  - `AdminUtils` added `sudo_set_max_timelocked_commits_per_hotkey`.
  - The events `GammaEmissionMinted`, `GammaMinted`, `GammaSpent`, and `ServiceSet` lost their `spender` field, and the new event `MaxTimelockedCommitsPerHotkeySet` was added.
  - `GammaRuntimeApi` deposit types changed.
  - Other runtime API differences come from the changed call and extrinsic types.

### Data checks

- **Stored state matches the chain.** At block 9,549,700, netuids 1, 4, 19, and 64 have the same spot (`current_alpha_price_all`), `Swap.FeeRate`, `SubnetTAO`, and `SubnetAlphaIn` as the rows the collector stored.
- **Quotes match the fee identity.** At block 9,549,700, `sim_swap_tao_for_alpha` (10 TAO) and `sim_swap_alpha_for_tao` (the resulting alpha) on netuids 1 and 64 return the same fields as on spec 492. Both fees match `size * 33 // 65535`. Netuid 1 buy: fee 5,035,477, alpha out 1,703,886,490,354. Netuid 1 sell: alpha fee 857,988,161, TAO out 9,980,773,695.
- **Stake events match the fee identity.** Stored stake events from blocks 9,549,413 to 9,549,743 give these results:
  - 216 `StakeAdded` and 384 `StakeRemoved` events match the fee identity.
  - 89 `StakeAdded` events have fee 0, the same pattern seen on spec 492.
  - 2 `StakeAdded` events come from `burned_register` (netuid 24). Their fee is twice the identity (50,354 against 25,177), alongside `CollateralLocked`. This registration path exists in both specs. The analytics pass quarantines these events.

### Status

Spec 493 support was approved on 2026-11-20 and added. Fixtures captured read-only from Finney are in `tests/fixtures/chain/spec-493/`, and `tests/test_chain_parse_493.py` checks their golden values. Spec 493 trades use `stake-event-spec493-v1` and its flows use `capital-flow-spec493-v1`. The fields and the fee identity are the same as on spec 492. Migration `0009_btbs_spec493` adds 493 to the BTBS run spec check.

## Supported set

`SUPPORTED_SPECS` is `{491, 492, 493}`. `SdkChainReader.connect` accepts those specs and still raises `RuntimeUnsupported` for any other spec. The readiness checkpoints are unchanged: a dashboard without an `analytics_%` row stays 503, and a signals page without a strategy checkpoint stays 503.
