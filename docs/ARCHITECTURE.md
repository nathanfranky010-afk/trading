# Architecture

Phase 01 target architecture. Packages named here are created in Phase 02. This document is the contract those packages must follow.

## Quality goals

- Read-only chain access. The process has no wallet and no call path that reaches `Client.execute`, `Client.submit_call`, or `Client.submit_shielded`.
- Restart-safe ingestion. A crash loses at most the in-flight block transaction.
- Exact chain integers in the database. Floats appear only inside SDK display helpers and are not persisted as authority.
- Reprocessing from local raw payloads when a parser improves, without rewriting history in place. New parser versions append derived rows.
- Live collection stays up while backfill and analytics are slow.

## Runtime view

Four OS processes share one database and do not share an event loop.

| Process | Role | Budget |
| --- | --- | --- |
| `btis-live` | Finalized-block subscription, subnet refresh, pool snapshot, raw persistence | One chain socket, bounded batch size, highest priority |
| `btis-backfill` | Archive walks, CoinGecko, optional Taostats, local files | Separate concurrency and rate limit |
| `btis-analytics` | Transactions, candles, flows, whales, anomalies, indicators, features | Reads committed facts, writes derived tables |
| `btis-api` | FastAPI on localhost | Read-only database role |

`btis-live` writes chain facts and checkpoints. It does not compute indicators. `btis-analytics` is idempotent and lags the chain on purpose. A stale analytics cursor is a health metric, not a reason to block ingestion.

```text
chain_subscribeFinalizedHeads
        │
        ▼
  btis-live ── writes ──► raw blocks, events, snapshots, checkpoints
        │
        │  archive / CoinGecko / Taostats / files
        ▼
  btis-backfill ── writes ──► same fact tables, source = backfill
        │
        ▼
  btis-analytics ── writes ──► trades, candles, flows, whales,
                               anomalies, indicators, features
        │
        ▼
  btis-api ── reads ──► SQL views and repositories
```

## Dependency rule

```text
workers → collectors / analytics / api
collectors, analytics, api → core protocols
blockchain, providers, database → implement core protocols
core → no SDK, no SQLAlchemy, no HTTP framework
```

Configuration is constructed in `app/config` and passed into adapters. Collectors receive already-built ports.

## Core types

`app/core` owns:

- `Rao`, `AlphaRao`: integers newtyped so TAO rao and alpha rao cannot be added.
- `SpecVersion`, `BlockNumber`, `NetUid`, `LifecycleId`.
- `ChainBlock`: hash, parent, number, timestamp, extrinsics, events, spec version.
- `DomainError` hierarchy: `ChainUnavailable`, `RuntimeUnsupported`, `ParseError`, `QualityError`, `ConfigError`.
- Pure functions for fee split, spot reconciliation, flow residual, and candle buckets. They take integers and return integers or `Decimal`. They do not call the network.

## Ports

```text
ChainReader
  connect / close
  spec_version() -> int
  finalized_height() -> int
  subscribe_finalized() -> headers
  block(height) -> ChainBlock
  events(height) -> list[RawEvent]
  storage(pallet, item, keys, height) -> value
  runtime(api, method, params, height) -> value
  map(pallet, item, height) -> list[pair]

MarketStateReader
  dynamic_info(netuid, height) -> DynamicInfo | None
  dynamic_info_all(height) -> list
  alpha_price_rao(netuid, height) -> int
  alpha_prices_rao(height) -> dict[int, int]
  quote_tao_for_alpha(netuid, tao_rao, height) -> Quote
  quote_alpha_for_tao(netuid, alpha_rao, height) -> Quote

TaoUsdProvider
  candles(start, end) -> list[TaoUsdPoint]   # each point carries provider, retrieved_at

HistoricalPoolProvider     # optional
  pool_history(...) -> list[ExternalPoolPoint]

UnitOfWork
  commit the block, its facts, and the checkpoint, or roll all of them back

Clock
  now() -> aware UTC datetime
```

`MarketStateReader` is a facade over `ChainReader` so collectors do not scatter storage names. The facade is still an adapter: the names it calls are the verified ones in [BLOCKCHAIN_INTEGRATION.md](BLOCKCHAIN_INTEGRATION.md).

## Collector behavior

### Live loop

1. Connect with explicit endpoint, fallbacks, and archive endpoints from configuration. Defaults match SDK `settings.py` for `finney`.
2. Record `spec_version`. Subscribe to finalized heads.
3. On each header, resolve the block hash. The subscription payload has `parentHash` and no hash field (verified). Fetch the block and `System.Events` at that hash.
4. If `number != last_committed + 1`, enter gap repair before accepting the new head.
5. If `parentHash != last_committed.hash`, enter rewind.
6. Parse with the registry for this `spec_version`. Unknown event variants are stored raw and counted. Known variants also produce typed rows.
7. Refresh subnet lifecycles when `NetworkAdded` or `NetworkRemoved` appears, and on a timer even if those events were missed.
8. Read dynamic info for every open lifecycle at this height and insert pool snapshots.
9. Commit. Only then is the height durable.
10. On `CancelledError`, roll back the open transaction and exit.

Polling fallback uses the same persist function. Subscription and polling share one lock so they cannot commit the same height concurrently. The unique key is the second guard.

### Subnet refresh

`NetworksAdded`, `NetworkRegisteredAt`, `SubnetMechanism`, `SubnetOwner`, `SubnetOwnerHotkey`, `TokenSymbol`, `SubnetIdentitiesV3`, and `SubnetworkN` are map or per-netuid reads. Hyperparameters use `get_subnet_hyperparams_v3` and are stored as a JSON document plus `spec_version`, because the name set is runtime-dependent.

Display names prefer `SubnetIdentitiesV3.subnet_name` when the identity exists. Otherwise the collector UTF-8 decodes the byte vector on dynamic info. Both forms were observed for netuid 1 (`Apex`).

### Historical jobs

`collection_jobs` rows hold source, cursor, range, status, and error. Workers lease a job with `SELECT … FOR UPDATE SKIP LOCKED`. Chunk size and sleep are per source. A chunk failure stores the exception class and retries with backoff. Permanent conditions (`StorageFunctionNotFound` below the dTAO runtime, HTTP 401 from Taostats, HTTP 429 after the retry budget) mark the span in `data_quality_reports` and move the cursor only across spans that were classified, never across spans that were skipped silently.

### Analytics

Consumes `analytics_checkpoints`. Rebuilds a range by deleting derived rows for that range and parser version, then inserting. Raw tables are immutable to analytics. A formula change is a new `formula_version`, leaving the previous rows in place until an explicit rebuild job replaces that version.

## Parsing model

Events fall into three layers:

| Layer | Examples | Use |
| --- | --- | --- |
| Raw | full event dict, positional or named attributes | Reprocessing, audit |
| Typed chain | transfers, stake events, network lifecycle, fee paid, extrinsic success | Warehouse facts |
| Market | buys, sells, root stake, non-swap transfers | Only after the typed mapping for that spec is tested |

SDK 11.3.0 decodes `StakeAdded` and `StakeRemoved` as positional tuples. The live attribute order matches the runtime event definition: coldkey, hotkey, tao amount, alpha amount, netuid, fee. `StakeAndHotkeyTransferred` arrived as a named dict. The parser accepts both shapes and records `attribute_shape`.

Spec 491 mapping for the two stake events is fixed in [MARKET_CALCULATIONS.md](MARKET_CALCULATIONS.md). A newer spec that changes field order fails the parser test and stays raw until the test is updated.

## Failure and recovery

| Condition | Behavior |
| --- | --- |
| Socket drop | SDK rotates `fallback_endpoints`. The worker also recreates the client if the rotation raises |
| State discarded on a lite node | SDK retries `archive_endpoints` inside `RpcSubstrate._read` |
| Decode error on one extrinsic | SDK returns `None` for that extrinsic when `ignore_decoding_errors` is set. Store a placeholder row and a quality issue |
| Unknown storage item | Quality issue `runtime_unsupported`. Job continues with the fields that exist |
| Database unavailable | Stop committing, keep the chain subscription only long enough to close it, exit non-zero so systemd restarts |
| Finalized parent mismatch | Rewind derived and fact rows above the fork, inside one maintenance transaction, then resume |
| Process signal | Cancel the loop, rollback, close the socket |

Finalized GRANDPA reorgs are rare. The parent check still runs because the system must recover if the provider or our own gap filler serves a conflicting hash.

## Observability

`system_health` receives samples from each process: chain connected, best finalized height seen, last committed height, lag in blocks, last error class, job cursors, database ping, and process CPU, RSS, and disk free. Logs are JSON lines with `process`, `height`, `spec_version`, and `job_id`. Secrets and endpoint credentials are redacted.

## API boundary

The API process uses the reader role and returns warehouse rows. It does not call the chain on the request path. Collection status comes from `collection_checkpoints` and `system_health`. That keeps a slow RPC out of the HTTP latency and keeps the API usable while the chain is down.

## What Phase 02 is allowed to create

Package directories, `pyproject.toml`, tool configuration, `.env.example`, `.gitignore`, `.cursor/rules`, and a failing import smoke test. No schema, no chain connection in production code, and no collector loop. Those start at Phases 03 and 04.
