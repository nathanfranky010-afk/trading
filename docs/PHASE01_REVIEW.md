# Phase 01 review — 2026-11-20

This review inspects the repository that is already here. It does not add application code, a migration, or a collector run. It was accepted when Phase 02 was requested.

## Requirements

BTIS collects, stores, and serves public Bittensor market data. It does not sign, submit, or broadcast. Amounts stay in integer rao. A missing observation stays NULL.

The module list in the master prompt is the requirement set: discovery, finalized-block collection, historical backfill, the PostgreSQL tables, wallet and whale records, capital flows, anomalies, point-in-time features, a localhost read API, and process supervision. Strategy, backtesting, risk, and execution stay outside BTIS even though later schemas `btas`, `btss`, and `btbs` already exist in this tree. Those schemas are preserved. This review does not extend them.

## What was verified on the installed SDK

Package `bittensor` 11.3.0 with `bittensor-core` 0.1.9, from `BTIS/.venv`. Python 3.10.12 on x86_64. PostgreSQL on `127.0.0.1:5432` was accepting connections. No database was queried.

These `Client` methods are present: `spec_version`, `finalized_block`, `block`, `block_time`, `block_info`, `blocks`, `query`, `at`.

`SwapRuntimeApi` exposes `current_alpha_price`, `current_alpha_price_all`, `sim_swap_tao_for_alpha`, and `sim_swap_alpha_for_tao`. `SubnetInfoRuntimeApi` exposes `get_dynamic_info`. `StakeInfoRuntimeApi` exposes `get_stake_info_for_coldkey`.

`SubtensorModule` storage in the generated catalog includes `SubnetTAO`, `SubnetAlphaIn`, `SubnetAlphaOut`, `SubnetVolume`, `SubnetMovingPrice`, `NetworkRegisteredAt`, `SubnetMechanism`, and `BlockEmission`. `Swap` storage includes `FeeRate` and `SwapBalancer`. `SubnetGammaPrice` is not in that catalog. The SDK constant `U16_MAX` is 65535. `settings.BLOCKTIME` is 12.0. `settings.FINNEY_GENESIS_HASH` is `0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03`. That constant was not compared with a genesis block hash from a node.

Public endpoints in `bittensor.settings`:

| Role | URL |
| --- | --- |
| Finney | `wss://entrypoint-finney.opentensor.ai:443` |
| Fallbacks | `wss://lite.chain.opentensor.ai:443`, `wss://lite.sub.latent.to:443` |
| Archive | `wss://archive.chain.opentensor.ai:443`, `wss://archive.sub.latent.to:443` |

## Live read

One read-only `Subtensor("finney", retry_forever=False)` session. No extrinsic was submitted. `sim_swap_*` was not called.

| Check | Result |
| --- | --- |
| `spec_version()` | 492 |
| `finalized_block()` | 9,544,331 |
| `block_time()` | 12.0 |
| `is_fast_blocks()` | false |
| Block time | 2026-11-20T00:48:48Z |
| Extrinsics in that block | 22 |
| Header hash | present |
| `SubtensorModule.SubnetTAO` for netuid 1 | present, integer |
| `SubtensorModule.SubnetGammaPrice` for netuid 1 | present, still outside the generated catalog |

The supported parser set in code remains `{491}`. `SdkChainReader.connect` rejects spec 492. This review did not decode spec 492 events with the spec 491 parser and did not add spec 492 to the supported set.

## Architecture

The runnable tree is the repository root `app/`, `tests/`, `migrations/`, and `config/`. The virtualenv and secrets stay under `BTIS/`. `import bittensor` stays inside `app/blockchain/`.

```text
ChainReader (app/blockchain)
        │  finalized blocks, storage, runtime APIs
        ▼
collectors → processing → schema btis
        │
        ▼
read API on localhost
```

`retry_forever` stays false. Writes use integer rao. NULL means the value was not observed. The fee identity `stake-event-spec491-v1` applies to the spec 491 parser only.

## Database

Schema `btis` already has the master-prompt tables: `blocks`, `extrinsics`, `blockchain_events`, `subnets`, `subnet_metadata_history`, `subnet_snapshots`, `subnet_pool_snapshots`, `alpha_price_history`, `tao_price_history`, `market_transactions`, `market_candles`, wallet tables, `capital_flows`, `subnet_emissions`, `technical_indicators`, `whale_events`, `market_anomalies`, `trading_features`, checkpoints, jobs, quality reports, and `system_health`. Lifecycle identity is `subnet_lifecycles`, so a reused netuid does not overwrite an earlier market. Root is mechanism 0 and is not an Alpha AMM. The design is in `docs/DATABASE_DESIGN.md` and `docs/DATA_DICTIONARY.md`. No migration is proposed here.

## Data-source limits

The 2026-11-19 source notes recorded spec 491 and are historical. The live head is now spec 492. CoinGecko and Taostats were not called again. Taostats still requires a key. Pre-dTAO history is not reconstructed. A missing spot or fee stays NULL. The SDK genesis constant is not a substitute for a node read of block 0.

## Plan

Phases 02 through 15 already have code in this tree. That code stays as it is. The open gate is spec 492: typed market rows stay off until a parser suite exists for that spec. No phase after this review starts without approval.

| Criterion | Met |
| --- | --- |
| SDK methods used by the design exist on the installed package | Yes |
| A live Finney read recorded spec, height, block time, `SubnetTAO`, and gamma | Yes |
| Spec 492 is documented as unsupported | Yes |
| No application code was changed | Yes |
| Approval before any further change | Accepted when Phase 02 was requested |
