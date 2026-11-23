# Bittensor Trading Intelligence System (BTIS)

## Master prompt for Cursor Agent

### 1. Role and objective

Act as a senior software architect, blockchain engineer, database engineer, quantitative trading researcher and Python developer. Design and implement a production-grade Bittensor Trading Intelligence System that automatically collects, processes, stores and analyzes Bittensor blockchain and subnet market data for future TAO ↔ Alpha quantitative trading.

Current scope: data collection, processing, storage, monitoring and market intelligence. Do not implement real-money trading, transaction signing or broadcasting.

### 2. Technology stack

- Ubuntu 22.04 LTS (amd64), Python 3.10+ (select a version compatible with the SDK).
- PostgreSQL, pgAdmin 4, SQLAlchemy 2.x, Alembic.
- Official Bittensor SDK and compatible Substrate RPC, Asyncio.
- Pydantic, Pandas, NumPy, FastAPI, Pytest.
- systemd, environment variables, YAML, Git.
- Pin compatible dependencies.

### 3. Development principles

Follow Clean Architecture, SOLID, DRY, separation of concerns, modular interfaces, strong typing, dependency injection where appropriate, centralized configuration and error handling, structured logging, transaction safety, automatic recovery, comprehensive testing and security by design.

Verify official Bittensor documentation, installed SDK interfaces, runtime metadata and network mechanisms before implementation. Never invent RPC methods, endpoints, events, storage keys, response fields or formulas. Document unsupported functionality and source limitations rather than fabricating data.

### 4. Functional modules

#### Module 01 — Automatic subnet discovery

Discover all active subnets automatically. Collect verified netuid, name, symbol, owner, registration block/time, lifecycle status, Alpha price in TAO, TAO/Alpha reserves, supply, emissions, participant count and relevant hyperparameters. Detect new and deregistered subnets and metadata changes. Preserve historical records, handle netuid reuse using lifecycle identities, and distinguish root from tradable Alpha markets.

#### Module 02 — Real-time blockchain collection

Operate continuously 24/7. Collect block numbers, hashes, parent hashes, timestamps, extrinsics, events, fees, TAO transfers, staking/unstaking, Alpha acquisitions/disposals, pool changes, emissions and runtime upgrades. Subscribe to finalized blocks where supported, with polling fallback. Decode nested/batch calls and distinguish successful from failed operations. Persist checkpoints atomically with data, reconnect automatically, recover missing blocks, support configurable RPC failover, prevent duplicates, handle runtime upgrades and reorganizations, and shut down gracefully.

#### Module 03 — Historical market data

Support archive nodes, verified third-party providers and local datasets. Backfill available Alpha prices, TAO/USD prices, reserves, trades, volumes, emissions, wallet activity, market capitalization and subnet lifecycle changes. Support 7, 30, 90, 180, 365 days and full available history. Use resumable jobs, independent resource budgets for live and historical collection, rate limits, exponential backoff with jitter, gap detection, validation and provenance. Distinguish missing values from zero. Report source coverage limitations.

#### Module 04 — PostgreSQL infrastructure

Design and document normalized tables for:

- blocks, extrinsics, blockchain_events
- subnets, subnet_metadata_history, subnet_snapshots, subnet_pool_snapshots
- alpha_price_history, tao_price_history, market_transactions, market_candles
- wallet_addresses, wallet_balance_snapshots, wallet_transactions, wallet_stake_positions
- capital_flows, subnet_emissions, technical_indicators, whale_events, market_anomalies, trading_features
- collection_checkpoints, collection_jobs, data_quality_reports, system_health

Define keys, uniqueness constraints, analytical indexes, appropriate time partitioning, transactional bulk inserts and idempotent writes. Store UTC timestamps, raw integer base units and exact numeric financial values; do not use floating point for authoritative balances/accounting. Use Alembic for schema changes. Produce an ER diagram and data dictionary.

#### Module 05 — Wallet and whale monitoring

Monitor public on-chain wallet activity: large TAO transfers, Alpha acquisitions/disposals, stake changes, subnet entries/exits, owner activity, repeated accumulation/distribution, unusual activity and holdings concentration. Configure thresholds by absolute TAO amount, relative liquidity, historical percentiles and estimated market impact. Store wallet, subnet, transaction ID, block, timestamp, type, amounts, value, reason, severity and supporting evidence. Do not infer common ownership without evidence.

#### Module 06 — Capital flow tracking

Track TAO entering/leaving pools, net flows, Alpha buy/sell volume, liquidity changes, relative subnet strength, wallet-level rotation and ecosystem capital distribution. Aggregate over 1m, 5m, 15m, 1h, 4h, 24h, 7d and 30d. Separate trading flows from emissions, liquidity movements and protocol adjustments. Do not classify every reserve change as a trade. Distinguish observed movements from inferred rotation. Document formulas and reconciliation.

#### Module 07 — Market anomaly detection

Detect sudden price moves, abnormal volume and flows, liquidity changes, whale accumulation/distribution, unusual volatility, transaction frequency, price-volume divergence, and stale/inconsistent data. Use percentage changes, rolling statistics, Z-scores, median absolute deviation, percentiles, moving averages and volume ratios as appropriate. Record evidence, calculation method, thresholds, severity and timestamps. Deduplicate and rate-limit alerts. Anomalies are research signals, not guaranteed trading opportunities.

#### Module 08 — AI-ready feature engineering

Generate multi-timeframe features:

- Price: OHLC, simple/log returns, momentum, volatility, relative performance.
- Volume: buy/sell/total volume, buy-to-sell ratio, relative volume, momentum.
- Liquidity: reserves, growth, price impact, slippage, estimated executable buy/sell prices for configurable sizes.
- Flows: net inflow/outflow, momentum, acceleration, relative subnet strength.
- Indicators: SMA, EMA, RSI, MACD, Bollinger Bands, ATR, VWAP when executed trade data permits.
- Wallet: whale counts, buy/sell volumes, net accumulation and concentration.

Prevent look-ahead bias, leakage and survivorship bias. Maintain point-in-time correctness, feature availability timestamps, versions and source references. Export CSV and Parquet.

### 5. Market calculations

Distinguish Alpha/TAO and Alpha/USD prices, reference pool price, executed price, estimated executable price, realized volume, estimated market cap, FDV where applicable, liquidity, slippage, price impact, trading fees and network fees. Verify runtime-specific pricing and staking mechanics. Keep state-based and execution-based candles separate. Document formulas, units and assumptions.

### 6. Data quality

Detect missing blocks and intervals, duplicates, invalid timestamps/values, stale data, inconsistent reserves, unsupported runtimes, incomplete records and provider discrepancies. Preserve raw records, quarantine invalid data, generate quality reports and implement repair jobs. Never silently invent missing values.

### 7. Read-only REST API

Use FastAPI for health, collection status, active subnets, details, rankings, prices, candles, volume, reserves, flows, whale/wallet activity, anomalies, indicators, features, historical coverage and quality reports. Support pagination, filtering, sorting, validation, consistent errors and OpenAPI. Bind to localhost by default.

### 8. Monitoring and deployment

Monitor blockchain connectivity, latest finalized/processed block, lag, missing blocks, database status, backfill progress, failures, CPU, memory, disk and throughput. Provide structured logs, health checks, configurable alerts, backups, recovery procedures and systemd services with automatic startup and restart.

### 9. Security

Never hardcode credentials or commit passwords, seeds, private keys or API secrets. Provide .env.example. Use least-privilege database roles, validated external inputs and parameterized queries. Blockchain integration must be read-only and require no coldkey or hotkey private key. Do not install system-wide packages, alter existing databases or perform destructive operations without approval.

### 10. Proposed project structure

```text
BTIS/
├── app/
│   ├── core/
│   ├── config/
│   ├── blockchain/
│   ├── providers/
│   ├── collectors/
│   │   ├── subnets/
│   │   ├── blocks/
│   │   ├── historical/
│   │   ├── market/
│   │   └── wallets/
│   ├── database/
│   │   ├── models/
│   │   └── repositories/
│   ├── processing/
│   ├── analytics/
│   │   ├── indicators/
│   │   ├── capital_flows/
│   │   ├── whale_tracking/
│   │   └── anomalies/
│   ├── features/
│   ├── api/
│   ├── workers/
│   └── monitoring/
├── migrations/
├── config/
├── scripts/
├── tests/
├── datasets/
├── logs/
├── deployment/systemd/
├── docs/
├── .cursor/rules/
├── .env.example
├── .gitignore
├── alembic.ini
├── pyproject.toml
└── README.md
```

### 11. Testing

Implement unit, integration, database, client, backfill, financial calculation, quality, API, recovery, deduplication and runtime compatibility tests. Use synthetic fixtures and verified sample records. Test restarts, disconnects, missing blocks, repeated events and partial writes. Never broadcast transactions in tests. Report actual test results.

### 12. Implementation roadmap

Complete, test and document each phase before advancing. Wait for approval between phases.

- [ ] Phase 01 — Requirements and architecture design
- [ ] Phase 02 — Project initialization and configuration
- [ ] Phase 03 — PostgreSQL infrastructure
- [ ] Phase 04 — Bittensor blockchain connectivity
- [ ] Phase 05 — Automatic subnet discovery
- [ ] Phase 06 — Real-time blockchain collection
- [ ] Phase 07 — Historical data backfill
- [ ] Phase 08 — Market data processing
- [ ] Phase 09 — Wallet and whale monitoring
- [ ] Phase 10 — Capital flow tracking
- [ ] Phase 11 — Market anomaly detection
- [ ] Phase 12 — Technical indicators and AI-ready features
- [ ] Phase 13 — REST API
- [ ] Phase 14 — Monitoring and deployment
- [ ] Phase 15 — Integration testing and optimization

### 13. Documentation

Maintain README.md and the following files under docs/: REQUIREMENTS.md, ARCHITECTURE.md, DATABASE_DESIGN.md, DATA_DICTIONARY.md, DATA_SOURCES.md, BLOCKCHAIN_INTEGRATION.md, MARKET_CALCULATIONS.md, API_REFERENCE.md, INSTALLATION.md, DEPLOYMENT.md, TESTING.md, SECURITY.md, DEVELOPMENT_ROADMAP.md, PROGRESS.md and KNOWN_LIMITATIONS.md. Synchronize documentation with implementation.

### 14. Initial task — Phase 01 only

Inspect the existing repository and conventions. Verify SDK and data sources; evaluate feasibility, runtime dependencies and historical coverage. Design architecture, schema, module interfaces and roadmap. Define measurable acceptance criteria for every phase. Document assumptions, risks and unresolved questions. Preserve existing functionality.

Present the architecture, requirements, directory structure, database design, data source evaluation and implementation plan for review. Do not write implementation code until approval. Wait for approval before Phase 02.

---

## Reusable prompt for subsequent phases

Implement Phase [NUMBER] — [NAME] of BTIS. Review existing source code, architecture, development principles, database design and progress. Follow the approved architecture.

1. Analyze current implementation and phase dependencies.
2. Implement only the approved phase; reuse components and preserve working functionality.
3. Verify external API and blockchain interfaces.
4. Implement tests and error handling; run relevant tests and resolve issues.
5. Update documentation and docs/PROGRESS.md.
6. Report modified files, actual test results, known limitations and acceptance criteria.

Do not implement subsequent phases or fabricate data or test results. Stop and wait for approval.

## Future platform direction (outside current scope)

BTIS (Intelligence) → BTAS (Analysis) → BTSS (Strategy) → BTBS (Backtesting) → BTRS (Risk) → BTES (Execution).

## Planning note

The stack and schema are proposed design decisions. SDK interfaces and historical provider capabilities have not been independently verified; verification is a Phase 01 requirement.
