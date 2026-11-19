# BTIS and BTAS readiness for BTSS

Measured on 2026-11-19 from branch `BTSS-repo` at commit `e439991`. The production database was read with the reader role. Nothing was migrated, stamped, or written. No chain socket was opened for this audit. The last recorded live probe remains the one in `docs/PROGRESS.md` and `docs/BLOCKCHAIN_INTEGRATION.md`: Finney, spec 491, block time 12 seconds.

## What this checkout actually contains

The tracked application has SQLAlchemy models for the BTIS warehouse, migration `0001_initial_schema`, configuration, logging, and worker commands. `btis-live`, `btis-backfill`, and `btis-analytics` load configuration and return. They do not open the chain or the database.

These packages are docstrings only: `app/blockchain`, `app/collectors`, `app/processing`, `app/providers`, `app/features`, `app/monitoring`, `app/api`, and the analytics packages `indicators`, `capital_flows`, `whale_tracking`, and `anomalies`. There is no `sim_swap` call, no spot-price call, and no trade classifier in this tree.

`docs/PROGRESS.md` still says the workspace was empty and PostgreSQL was stopped. That file is not the current machine state. PostgreSQL 14 is up. Database `btis` exists and holds the rows below. Database `btis_test` exists.

BTAS research tables are not in this branch and are not in production. Schema `btss` does not exist.

## Production warehouse `btis`

Alembic revision, read with the migrate role: `0001_initial_schema`. The reader and writer roles cannot read `alembic_version`.

| Measurement | Result |
| --- | --- |
| Blocks | 208, numbers 9,541,914 through 9,542,121, no gaps |
| Block times | 2026-11-19 11:45:24 through 12:26:48 America/New_York |
| Spec on every stored block | 491 |
| Null parent hashes | 0 |
| Extrinsics | 3,630 (3,600 success, 30 failed) |
| Events | 42,364 |
| Checkpoint | `live_blocks` = 9,542,121, updated 2026-11-19 12:27:21 America/New_York |
| Pool snapshots | 25,671 rows, 199 distinct blocks |
| TAO and alpha reserves null | 0 |
| Volume counter and moving-price bits null | 0 |
| Spot price null | 25,671 |
| Fee rate null | 25,671 |
| Gamma bits and quote-weight bits null | 25,671 |
| Subnet snapshots | 387 rows, 3 distinct blocks (9,541,922 through 9,541,948) |
| Lifecycles | 129 open: 128 `alpha_amm`, 1 `root`. None ended |
| Root | netuid 0, mechanism 0, `registered_at_block` 0 |
| Other registration blocks | 1,411,451 through 9,535,926 |

Empty tables: `alpha_price_history`, `tao_price_history`, `market_transactions`, `market_candles`, `capital_flows`, `whale_events`, `market_anomalies`, `technical_indicators`, `trading_features`, `subnet_emissions`, `wallet_addresses`, `data_quality_issues`, `collection_jobs`, `system_health`.

Stake-related events are stored and not classified:

| Event | Rows |
| --- | ---: |
| Transfer | 1,567 |
| StakeRemoved | 412 |
| StakeAdded | 376 |
| StakeTransferred | 120 |
| StakeSwapped | 19 |
| StakeMoved | 16 |
| StakeAndHotkeyTransferred | 9 |
| StakeLocked | 2 |

Moving-price bits are the chain moving price, not spot. This checkout does not compute spot from them.

## Test database

`btis_test` is stamped `0003_btas_contracts`. This branch has no such revision file. `tests/test_schema.py` therefore fails before it can inspect the schema. Production was not changed. The test database was not stamped back.

## Suite run during this audit

From the repository root, with `PYTHONPATH` set to that root, the project virtualenv, and `BTIS_LIVE_TESTS` unset:

```text
BTIS/.venv/bin/pytest
```

Result: **26 passed, 1 failed, 1 warning in 0.69s**. The failure is `tests/test_schema.py::test_phase03_schema_exit_criteria` with `Can't locate revision identified by '0003_btas_contracts'`. The warning is Alembic's `path_separator` notice.

## What a strategy can and cannot see

A BTSS strategy is not allowed to call the network or treat a missing input as zero. On the current warehouse, every strategy that needs a closed price, a classified trade, a candle, a flow, a whale row, a runtime quote, a TAO/USD print, or a regime label is blocked. The raw material for a later classifier is the stake events and the reserve snapshots. That classifier is not in this tree.

Configured quote sizes in `config/base.yaml` are 1, 10, 100, and 1,000 TAO. No quote has been stored. Whale settings are absolute 1,000 TAO, reserve fraction 0.01, percentile 0.99, and price impact 0.02. Percentile and price impact have no implementation here. The stored span is about 41 minutes, which is shorter than a 26-bar or 30-bar lookback on a 5-minute clock.
