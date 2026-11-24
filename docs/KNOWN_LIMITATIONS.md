# Known limitations

These are facts from the Phase 01 verification. Later phases must not hide them by inventing values.

## Collector runtime labels (found 2026-11-20, fixed 2026-11-21)

- Until 2026-11-21 the collector checked the runtime only at connect and labeled each block with the head spec at collection time. It now labels each block from `System.LastRuntimeUpgrade` at that block, and rejects an unsupported runtime before writing it. Connect stays open when the chain head is a later spec. Specs 491, 492, 493, and 494 have profiles. Spec 495 does not. Risk, paper, and unsigned execution still accept only 491, 492, and 493.
- Rows stored before the fix keep their labels. In `btis_test`, blocks 9,549,410 to 9,549,412 were executed by spec 492 and are still labeled 493, by decision. The stake and flow formulas of 492 and 493 are the same, so only the formula version name of their derived rows differs. No `runtime_upgrades` row exists for the 492 → 493 boundary in `btis_test`, because those blocks were stored before the table existed.

## Extrinsic signers (found 2026-11-21)

- Some extrinsics carry a `MultiAddress::Raw` address, for example block 9,550,131, extrinsics 3 (`MevShield.submit_encrypted`) and 4 (`SubtensorModule.add_stake_limit`). A raw address has no SS58 form, so `extrinsics.signer` is NULL and `call_json.signer_address` keeps the address as decoded. Wallet attribution does not use these extrinsics.

## Chain and SDK

- The installed SDK is 11.3.0. Its generated storage catalog does not include `SubnetGammaPrice`, which is readable on spec 491. It also does not include items that the public code browser mentions and this runtime rejects (`SubnetGammaIn`, `UserLiquidityEnabled`).
- `Client` has no public `events()` method. Events are a storage query.
- `AsyncSubtensor` and `MockSubtensor` are not in v11.
- `subnets.all()` returns tempo, burn, and neuron count. It does not return name, owner, price, or reserves.
- `alpha_prices()` returns Python floats. Persistence must use the runtime integer.
- `quote_stake` takes a float TAO amount. Persistence quotes must pass integer rao to the runtime API.
- Dynamic info `emission` is 0 because the runtime function assigns 0. The useful series are `*_emission` fields.
- Dynamic info `tao_in` is the TAO reserve (`SubnetTAO`), despite older comments that describe it as a per-block injection. The per-block series is `tao_in_emission`.
- `SubnetVolume` comments disagree with the observed magnitude. The raw integer is stored. Display division by 1e9 is a labeled helper.
- `get_subnet_to_prune` returned netuid 84 while that subnet was still in `NetworksAdded`. It does not close a lifecycle.
- `NetworkAdded` and `NetworkRemoved` did not appear in the 12-block sample. Their shapes are taken from the published event enum and need a live fixture the first time they occur.
- A second `StakeRemoved` deposit path emits a 0 fee for non-swap transfers. The classifier treats fee 0 plus a sibling transfer event as `stake_transfer`. A dedicated fixture is still required in Phase 08.
- Shielded extrinsics are not decrypted. Only their later public effects are visible.
- The subscription header has no block hash. An extra fetch is required.
- Block 1,000 (2023-03-20) has a body and no `SubnetTAO` storage item. Pre-dTAO alpha history is unavailable.
- Public archive coverage was proven at specific heights, not as a guarantee that every intermediate height and every storage map is retained.
- Neuron count is `SubnetworkN`, not the number of distinct coldkeys.
- Stake valuation and market cap ignore exit slippage. Executable prices come from quotes.
- The 21 million alpha cap used in some FDV discussions was not read from storage. FDV waits until a constant or an explicit parameter exists.
- `NetworkAdded`'s second `u16` has no verified meaning in the sample. It stays inside the raw event.

## Market data providers

- TAO/USD is off-chain. CoinGecko's public demo responded for the spot price and a 1-day chart. Longer history, rate limits, and plan caps were not measured.
- CoinGecko market cap and volume refer to TAO the exchange asset.
- Taostats v1 requires an API key. The unauthenticated call returned 401. No Taostats row will be loaded until a key is present.
- Taostats `/api/` routes are retired as of 2026-11-09.
- Gamma columns described by Taostats are nullable and are not a reason to fabricate chain gamma on specs where the storage item is missing.

## Warehouse scope

- Free-balance snapshots cover watched and whale-related addresses, not the full account map, each block.
- Concentration uses only wallets BTIS has snapshotted and is NULL when that set is incomplete.
- Relative strength is NULL when any open AMM subnet is missing from the bucket.
- Execution candles and VWAP do not exist for periods before the event backfill has run.
- Every-block snapshots for 129 subnets are on the order of 339 million pool rows per year. That is an accepted storage cost of the default, and it can be revisited before Phase 06.

## Environment

- PostgreSQL 14 is installed and the cluster is stopped. Phase 01 did not start it, create a database, or apply a migration.
- SQLAlchemy, Alembic, FastAPI, Pytest, and a Postgres driver are not installed yet.
- The `Trading` workspace was empty. There is no previous application behavior to preserve.
