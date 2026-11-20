# Requirements

Phase 01 specification for BTIS. Each later phase must satisfy the acceptance criteria in [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) and the module criteria below.

## Objective

Build a production-grade, read-only system that discovers Bittensor subnets, ingests finalized blocks, stores exact on-chain quantities, and produces market, wallet, anomaly, and feature datasets for later TAO ↔ Alpha research.

## In scope

- Automatic subnet discovery and lifecycle history, including netuid reuse.
- Continuous finalized-block collection with polling fallback, reconnect, and gap repair.
- Historical backfill from archive nodes, optional third-party providers, and local files.
- PostgreSQL storage with idempotent writes, UTC timestamps, and integer base units.
- Wallet and whale observations derived from public events and explicit evidence.
- Capital-flow aggregates that separate trades, emissions, liquidity injections, and protocol residuals.
- Anomaly records with method, threshold, evidence, and severity.
- Point-in-time features exportable to CSV and Parquet.
- A localhost read-only HTTP API.
- Health, lag, backups, and systemd supervision.

## Out of scope

- Order signing, coldkey or hotkey use, transaction broadcast, and MEV-shield submission.
- Strategy, backtesting, risk, and execution (the later BTAS → BTES line).
- Treating anomalies or features as trade recommendations.
- Inferring that two addresses share an owner.
- Filling gaps with interpolated prices, zero-filled volumes, or estimated blocks.

## Environment constraints

The original Phase 01 notes below described an empty workspace. Re-checked on 2026-11-20 without changing code:

- Ubuntu, x86_64, Python 3.10.12.
- `.venv` at the repository root: `bittensor` 11.3.0, `bittensor-core` 0.1.9, SQLAlchemy 2.0.58, Alembic 1.20.1, FastAPI 0.162.5, Pytest 9.2.0, psycopg 3.3.9, Pydantic 2.14.4, Pandas 2.3.3, NumPy 2.2.6.
- PostgreSQL on `127.0.0.1:5432` was accepting connections. No database was queried.
- The live Finney head is spec 492. The typed parser set is `{491, 492}` after the metadata comparison and fixture suite in `docs/RUNTIME_COMPATIBILITY.md`. Spec 493 remains unsupported.

Verified on this machine during the original Phase 01:

- Ubuntu 22.04, x86_64, Python 3.10.12. The installed SDK supports Python 3.10 through 3.14.
- `bittensor` 11.3.0 and `bittensor-core` 0.1.5.
- PostgreSQL 14.24 client and a 14/main cluster on port 5432. The cluster status is `down`. SQLAlchemy, Alembic, FastAPI, Pytest, asyncpg, and psycopg are not installed. Pydantic 2.14.1, Pandas 2.3.3, and NumPy 2.2.6 are already importable from the user site.
- Phase 02 creates a project virtualenv and pins dependencies. It does not install apt packages or start PostgreSQL.

## Global engineering rules

- Clean Architecture: collectors and analytics depend on protocols in `app/core`. SQLAlchemy, FastAPI, and the SDK stay in adapters.
- Strong typing at boundaries. Pydantic models for configuration and HTTP. Explicit units on every financial field.
- One transaction writes a block's rows and its checkpoint together.
- Structured logging under the application logger. The SDK logs on `bittensor.*` and installs no handlers.
- Configuration comes from YAML plus environment variables. Secrets live only in the environment.
- External inputs are validated. Queries are parameterized.
- NULL means the value was not observed. A stored zero means the chain or provider returned zero.
- Every derived number stores its formula version, source, and input block.
- Runtime `spec_version` is stored beside parsed events. A parser refuses a spec it has not been checked against, and the raw payload is kept.

## Module requirements

### Module 01 — Subnet discovery

Discover every subnet in `SubtensorModule.NetworksAdded`. For each netuid persist registration block (`NetworkRegisteredAt`), mechanism (`SubnetMechanism`), owner coldkey, owner hotkey, token symbol, identity, neuron count (`SubnetworkN`), tempo, burn, spot price, reserves, alpha outstanding, emissions fields, and hyperparameters.

Lifecycle identity is `(netuid, network_registered_at)`. A netuid that disappears from `NetworksAdded` closes that lifecycle. A later row with a new registration block opens another lifecycle. Root is netuid 0, mechanism 0, registration block 0. Tradable Alpha markets are mechanism 1.

Verified on spec 491: 129 added subnets, netuids 0 through 128, zero `NetworksAdded = false` rows. Absence means removed. `SubnetInfo` in the SDK is only tempo, burn, and neuron count. Name, symbol, owner, and reserves come from other reads listed in [BLOCKCHAIN_INTEGRATION.md](BLOCKCHAIN_INTEGRATION.md).

Acceptance: a discovery run records all 129 current netuids, classifies root separately, and a fixture with a changed `registered_at` creates a second lifecycle without overwriting the first.

### Module 02 — Real-time collection

Follow finalized heads with `Client.blocks(finalized=True)`, which calls `chain_subscribeFinalizedHeads`. When the subscription drops, poll `finalized_block()` and walk the gap. For each finalized height store the hash, parent hash, timestamp, decoded extrinsics, and `System.Events`.

Decode `Utility.batch`, `Utility.batch_all`, `Utility.force_batch`, `Utility.as_derivative`, `Proxy.proxy`, and `Multisig` wrappers. A call's success is `System.ExtrinsicSuccess` or `System.ExtrinsicFailed` at that extrinsic index. Nested calls inside a successful batch can still fail. `Utility.batch` records `BatchInterrupted` and continues to report the outer extrinsic as the docs describe; `batch_all` is atomic. Persist both the outer result and each `Utility.ItemCompleted` or item failure.

`MevShield.submit_encrypted` is visible as ciphertext. The read-only collector does not decrypt it. Economic effects appear later as ordinary events when the author executes the inner call. Store the shield submission and the later events as separate facts.

Checkpoint advance commits in the same transaction as the block. Restart resumes from the last committed height. A parent-hash mismatch rewinds to the last matching parent and rebuilds. Shutdown finishes the current block transaction or rolls it back.

Acceptance: tests cover disconnect, duplicate delivery, a missing height, a failed extrinsic beside a successful one, a nested batch, a partial transaction rollback, and a clean cancel.

### Module 03 — Historical backfill

Sources, in order:

1. Archive-capable chain reads. Public Finney client defaults include `wss://archive.chain.opentensor.ai:443` and `wss://archive.sub.latent.to:443`.
2. Taostats API v1, only when `TAOSTATS_API_KEY` is set.
3. Local files under `datasets/`, with a declared schema and checksum.
4. CoinGecko for TAO/USD only.

Verified archive reach through the Finney client on 2026-11-19:

| Label | Block | Timestamp | Result |
| --- | --- | --- | --- |
| 1 day | 9,534,073 | 2026-11-18T14:37:00Z | Block body and `SubnetTAO(1)` |
| 30 days | 9,325,273 | 2026-10-20T14:18:12Z | Block body and `SubnetTAO(1)` |
| 180 days | 8,245,273 | 2026-05-23T07:32:12Z | Block body and `SubnetTAO(1)` |
| dTAO start | 4,920,351 | 2025-02-13T21:41:24Z | Block body and `SubnetTAO(1) = 709219098` rao |
| Early chain | 1,000 | 2023-03-20T22:09:00Z | Block body present. `SubtensorModule.SubnetTAO` raises `StorageFunctionNotFound` |

Alpha pool history therefore starts at the dTAO upgrade block cited by the emissions documentation and confirmed readable. Earlier blocks remain chain history and are marked `runtime_unsupported` for pool fields.

Jobs are resumable, rate-limited, and use exponential backoff with jitter. Live collection and backfill have separate concurrency budgets. A coverage report lists the block span actually stored for each dataset.

Acceptance: a killed backfill resumes at the stored cursor; a pre-dTAO block is recorded as unsupported; a provider gap stays NULL.

### Module 04 — PostgreSQL

Normalized tables in [DATABASE_DESIGN.md](DATABASE_DESIGN.md). Alembic owns every DDL change. Authoritative balances use `NUMERIC`, never `DOUBLE PRECISION`. Writes are idempotent under the declared unique keys.

Acceptance: migration upgrade and downgrade on an empty database; reloading the same block inserts zero duplicate events; a u64-max and a u128 sample round-trip exactly.

### Module 05 — Wallet and whale monitoring

Build wallet facts from public events and balances. A whale event stores wallet, subnet lifecycle, extrinsic or event identity, block, time, type, raw amounts, TAO value, the threshold that fired, severity, and the evidence payload.

Thresholds are configurable by absolute TAO, fraction of `SubnetTAO`, rolling percentile, and estimated price impact from `SwapRuntimeApi` quotes. Ownership links are stored only when an event already names both accounts (`StakeTransferred`, `StakeAndHotkeyTransferred`, coldkey swap announcements).

Acceptance: a large stake and a same-subnet stake transfer produce different types; the transfer is not labeled a trade; no test creates a common-owner row from timing alone.

### Module 06 — Capital flows

Aggregate 1m, 5m, 15m, 1h, 4h, 24h, 7d, and 30d. User swap flow comes from `StakeAdded` and `StakeRemoved` on mechanism-1 lifecycles. Root stake, same-subnet transfers, emissions, and reserve residuals are separate measures. Formulas are in [MARKET_CALCULATIONS.md](MARKET_CALCULATIONS.md).

Acceptance: a fixture whose reserve increases by injection with no stake events shows user flow 0 and a protocol residual equal to the reserve change. The residual is not reported as buy volume.

### Module 07 — Anomalies

Detectors: return shock, volume shock, flow shock, reserve shock, whale accumulation and distribution, volatility, transaction-rate shock, price-volume divergence, and stale or inconsistent chain data. Methods are limited to percent change, rolling mean and standard deviation, z-score, median absolute deviation, percentile, moving average, and volume ratio. Each row stores the method name, parameters, input window, observed value, threshold, severity, and evidence ids.

Alerts deduplicate on `(detector, lifecycle, bucket)` and obey a cooldown. The API description calls them research signals.

Acceptance: the same shock in two overlapping windows yields one open anomaly; a missing price yields a data-quality anomaly and no price-shock anomaly.

### Module 08 — Features

Multi-timeframe features listed in the master specification. Each row has `as_of_block`, `available_at`, `feature_version`, and source ids. Calculation uses only rows with `block_number <= as_of_block`. Deregistered lifecycles stay in the table with `ended_at`. Exports are CSV and Parquet written by an explicit command, with a manifest of row counts and the maximum `as_of` included.

VWAP and executed-trade fields are NULL when the bucket has no execution candle. They are not copied from spot candles.

Acceptance: a feature at block N is unchanged when a later block is inserted; an export manifest rejects a row whose `as_of_block` is above the manifest maximum.

## API, operations, and security

The HTTP surface is specified in [API_REFERENCE.md](API_REFERENCE.md). It binds to `127.0.0.1` by default. Operations and security requirements are in [DEPLOYMENT.md](DEPLOYMENT.md) and [SECURITY.md](SECURITY.md).

## Unresolved questions

Recommended defaults are in the README. These remain explicit so approval can override them:

1. Whether Phase 03 may start the stopped PostgreSQL 14 cluster and create database `btis`.
2. Whether Taostats is in the first historical milestone. No key is configured, and the v1 API requires `Authorization`.
3. Whether CoinGecko's unauthenticated demo endpoint is acceptable for TAO/USD in production, given its rate limit and the vendor's stated history window.
4. Confirmation that every-finalized-block pool snapshots are required. At 12-second blocks and 129 subnets this is about 339 million snapshot rows per year before indexes.
5. `SubnetInfoRuntimeApi.get_subnet_to_prune` returned integer `84` while netuid 84 was still in `NetworksAdded`. The collector will store the value as a signal and will not close a lifecycle from it until the runtime function's contract is confirmed in Phase 04.
