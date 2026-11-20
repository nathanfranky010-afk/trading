# Runtime compatibility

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

## Supported set

`SUPPORTED_SPECS` is `{491, 492}`. `SdkChainReader.connect` accepts those specs and still raises `RuntimeUnsupported` for any other spec. The readiness checkpoints are unchanged: a dashboard without an `analytics_%` row stays 503, and a signals page without a strategy checkpoint stays 503.
