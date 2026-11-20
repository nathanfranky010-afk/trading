# Data sources

## Spec 492 parser comparison — 2026-11-20

A read-only session compared metadata at block 9,542,121 (spec 491) with finalized block 9,544,583 (spec 492). Stake, transfer, and fee event fields matched. Captured fixtures are in `tests/fixtures/chain/spec-492/`. `SUPPORTED_SPECS` is `{491, 492}`. The write-up is [RUNTIME_COMPATIBILITY.md](RUNTIME_COMPATIBILITY.md). Production live collection was not started.

## Re-verification — 2026-11-20T00:48:48Z

Read-only `Subtensor("finney", retry_forever=False)`. SDK `bittensor` 11.3.0. No wallet and no extrinsic.

| Check | Result |
| --- | --- |
| Spec | 492 |
| Finalized block | 9,544,331 |
| Block time | 12.0 seconds |
| Fast blocks | false |
| `SubnetTAO` netuid 1 | integer, present |
| `SubnetGammaPrice` netuid 1 | present, and still absent from the generated catalog |
| `sim_swap_*` | not called |
| Genesis hash from the node | not read. The SDK constant `FINNEY_GENESIS_HASH` is `0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03` |

The 2026-11-19 notes below remain the record of the spec 491 session. They are not the current head.

Verification window: 2026-11-19, about 14:37–14:40 UTC. Chain endpoint `wss://entrypoint-finney.opentensor.ai:443`. SDK `bittensor` 11.3.0. No wallet was loaded and no extrinsic was submitted.

## Source catalog

| Source | Role | Phase 01 result |
| --- | --- | --- |
| Finney RPC via SDK `Client` | Live head, finalized subscription, state, events, runtime APIs | Connected. Spec 491. Head 9,541,275. Finalized 9,541,273. Block time 12.0 s |
| SDK archive endpoints | Historical state and block bodies | Reads at 1, 30, and 180 days and at block 4,920,351 succeeded through the Finney client. The client is coded to retry archives after `StateDiscardedError`. This run did not isolate which socket served the old state |
| Public archive URLs | `wss://archive.chain.opentensor.ai:443`, `wss://archive.sub.latent.to:443` | Present in SDK `settings.ARCHIVE_ENDPOINTS['finney']`. Not dialed as a dedicated session in this phase |
| Lite fallbacks | `wss://lite.chain.opentensor.ai:443`, `wss://lite.sub.latent.to:443` | Present in SDK fallbacks. Not used as the primary in this phase |
| CoinGecko public demo | TAO/USD | `GET /api/v3/simple/price?ids=bittensor&vs_currencies=usd` returned USD 198.57. A 1-day `market_chart` returned 289 points |
| Taostats API v1 | Optional indexed pool history | `GET https://api.taostats.io/v1/subnets/pools?netuid=1` returned HTTP 401, body `Authorization Token is missing` |
| Taostats `/api/` paths | Retired | Vendor documentation reviewed 2026-10-12 says those paths stopped on 2026-11-09. BTIS will not call them |
| Local `datasets/` | Operator-supplied files | No files present |

## Chain facts used as inputs

Observed at finalized block 9,541,273 unless noted.

| Fact | Value |
| --- | --- |
| Runtime | `node-subtensor` spec 491, matching `System.LastRuntimeUpgrade` |
| Added subnets | 129, netuids 0–128, no `NetworksAdded=false` rows |
| Block time | `Aura.SlotDuration` → 12.0 seconds via `Client.block_time` |
| Block emission | `SubtensorModule.BlockEmission = 1000000000` rao (1 TAO) at this spec |
| Total issuance | `SubtensorModule.TotalIssuance = 11742174975727992` rao |
| Netuid 1 | Name Apex, symbol α, mechanism 1, tempo 99, neurons 256, registered at block 1,497,824, burn 500,000 rao |
| Netuid 0 | Mechanism 0, alpha price 1.0 TAO, `price_rao = 1000000000`, registration block 0 |
| Netuid 1 spot | `price_rao = 5941902` |
| Netuid 1 reserves at 9,541,273 | TAO `21925621381626` rao, alpha in `3690000159218249` rao, alpha out `2693525360769670` rao |
| Netuid 1 fee | `Swap.FeeRate = 33` |
| Netuid 1 balancer | `Swap.SwapBalancer = {quote: 499999994422994217}` |
| Netuid 1 volume counter | `858180347280373` |
| Netuid 1 gamma | `SubtensorModule.SubnetGammaPrice = {bits: 108763626747922982}` |
| Prune API | `get_subnet_to_prune` returned `84` while 84 was still added |

Dynamic info for netuid 1 also reported non-zero `alpha_out_emission` (`1000000000`), `alpha_in_emission` (`10634350`), and `tao_in_emission` (`63188`). The `emission` field was `0` for netuid 0 and netuid 1. The published `get_dynamic_info` implementation assigns `emission: 0`. BTIS treats that field as unused.

## SDK reads that match the live chain

These were called, not only listed:

- `Client.spec_version`, `block`, `finalized_block`, `block_time`, `block_info`
- `Client.blocks(finalized=True)` yielded header 9,541,276 with `parentHash` and without a hash field
- `Client.subnets.all`, `prices.alpha_price`, `prices.quote_stake`
- Storage: `SubnetTAO`, `SubnetAlphaIn`, `SubnetAlphaOut`, `SubnetVolume`, `SubnetMechanism`, `NetworkRegisteredAt`, `SubnetOwner`, `SubnetOwnerHotkey`, `TokenSymbol`, `FeeRate`, `SwapBalancer`, `BlockEmission`, `TotalIssuance`, `NetworksAdded`, `LastRuntimeUpgrade`
- Runtime: `SubnetInfoRuntimeApi.get_dynamic_info` for netuids 0 and 1
- Events through `System.Events` on the finalized block and the 12 blocks ending at 9,541,273

`get_all_dynamic_info` is in the generated runtime catalog and is the same struct as the verified single-netuid call. Phase 04 must call it once before the live loop depends on it.

## SDK surface that implementation will use

Public client methods only:

- Connection: `async with bt.Subtensor(network) as client`, with `fallback_endpoints`, `archive_endpoints`, and `retry_forever` available on the constructor.
- `client.blocks(finalized=True)` and height polling via `finalized_block`.
- `client.block_info(height)`, `client.at(height)`, `client.query`, `client.query_map`, `client.runtime`, `client.spec_version`.
- Namespace reads where they preserve integers: `subnets.all`, `subnets.info`, `subnets.subnet_identity`, `subnets.token_symbols`, `subnets.subnet_hyperparameters`, `prices.alpha_price`.
- `SwapRuntimeApi.current_alpha_price_all` through `client.runtime`, so the integer `price` field is stored before the SDK divides by `1e9`. The convenience `alpha_prices()` returns floats and is not the persistence path.
- Quotes through `SwapRuntimeApi.sim_swap_tao_for_alpha` and `sim_swap_alpha_for_tao` with integer rao arguments. `prices.quote_stake(netuid, amount_tao: float)` is a display helper.

`AsyncSubtensor` is gone in v11. `Client` does not expose a public `events()` method. Events are read with `client.query` on `System.Events` at the block hash. Code will not call `client._substrate`.

There is no `MockSubtensor` in v11. Tests use a fake `ChainReader` plus recorded JSON fixtures from this verification.

## Event samples that fix the parser

On the 12 blocks ending at 9,541,273:

| Event | Count | Attribute shape |
| --- | --- | --- |
| `Balances.Transfer` | 92 | Named: `from`, `to`, `amount` |
| `SubtensorModule.StakeAdded` | 9 | Tuple of 6 |
| `SubtensorModule.StakeRemoved` | 27 | Tuple of 6 |
| `SubtensorModule.StakeAndHotkeyTransferred` | 1 | Named dict matching the runtime struct |

The inspected block 9,541,273 also contained `System.ExtrinsicSuccess` (10), `System.ExtrinsicFailed` (1), `TransactionPayment.TransactionFeePaid` (7), `Utility.BatchCompleted` (1), `Utility.ItemCompleted` (2), and `MevShield.EncryptedSubmitted` (2). A later block's first `TransactionFeePaid` had keys `who`, `actual_fee`, `tip`.

Runtime event definitions used for the tuple order are `StakeAdded(AccountId, AccountId, TaoBalance, AlphaBalance, NetUid, u64)` and the same positional types for `StakeRemoved`. Deposit sites name the tao and alpha positions as documented in [MARKET_CALCULATIONS.md](MARKET_CALCULATIONS.md).

`NetworkAdded(NetUid, u16)` and `NetworkRemoved(NetUid)` are the lifecycle events in the published runtime. No instance occurred in the 12-block sample, so their attribute decoding is specified from that source and must be fixture-tested the first time one appears.

## CoinGecko

- Coin id `bittensor` resolved on the public API.
- 1-day chart timestamps span the same UTC day as the chain sample, with about 5-minute spacing (289 points), which matches the vendor's stated auto granularity for a 1-day window.
- Values are decimal USD prices, market caps, and volumes for the TAO asset on the provider's markets. They are not Alpha prices and not subnet market caps.
- The vendor documents a shorter history on demo and basic plans (two years) and coarser intervals as the window grows. Phase 01 called only the 1-day chart and the simple price. Older coverage is not yet measured.
- Every stored point keeps `provider=coingecko` and the raw payload. BTIS does not smooth or align these points onto block timestamps except by labeling the join as an as-of lookup.

## Taostats

The v1 pool-history documentation describes block-level `tao_in_pool`, `alpha_in_pool`, `price`, and `market_cap` as decimal strings, plus nullable gamma fields. That would be a useful backfill index. This environment cannot call it: there is no API key, and the live request was rejected with 401.

The old `/api/subnet/history/v1` route is retired as of 2026-11-09 and is out of scope.

Taostats remains an optional provider behind the `HistoricalPoolProvider` port. Rows ingested later carry `source=taostats` and are never merged into chain-authored columns. Disagreements become `data_quality_issues` of type `provider_discrepancy`.

## Local datasets

A file is eligible when a manifest beside it names the schema version, the SHA-256, the time range, and the upstream source. The loader rejects a file whose header does not match. Nothing in `datasets/` is shipped with Phase 01.

## Coverage matrix

| Dataset | From chain forward | Historical depth verified | External substitute |
| --- | --- | --- | --- |
| Finalized blocks and extrinsics | Yes, after go-live | Block bodies back to block 1,000 | None required |
| Events and stake trades | Yes | Not walked historically in Phase 01. Archive block bodies exist, so a backfill walk is feasible and is a Phase 07 job | Taostats only with a key |
| Alpha reserves and spot | Yes, every finalized block | State reads at 180 days and at block 4,920,351 | Taostats only with a key |
| Pre-dTAO alpha prices | Unavailable | `SubnetTAO` missing at block 1,000 | Do not invent |
| TAO/USD | CoinGecko | 1 day measured | Another provider would be a new port, not a silent fallback |
| Subnet gamma | Storage item exists on spec 491 and is absent from the SDK 11.3.0 generated catalog | One live read | Query by name. NULL when the item is missing |
| Wallet balances for all accounts | Not feasible every block | Spot reads exist per address | Snapshot the watched set only |
| Executed OHLC before go-live | Requires the event backfill | Not yet run | Absent until that job completes |

## Items the published code browser shows that this runtime did not list in the SDK catalog

`SubnetGammaPrice` is queryable on spec 491 and is missing from `bittensor._generated.storage`. `SubnetGammaIn` and `UserLiquidityEnabled` are not queryable and raise `StorageFunctionNotFound`. The collector's storage allow-list is therefore "verified on this spec," not "every name in the upstream git tree."

Phase 04 records the connected metadata version and fails a health check when `spec_version` moves until the parser suite has been run against a block of the new spec.
