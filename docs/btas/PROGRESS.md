# BTAS progress

## Phase 01 — BTIS readiness audit, requirements, and architecture

Status: **accepted** when Phase 02 was requested.

### What was inspected

- Mission prompt `BTAS_Cursor_Prompt.md`.
- BTIS docs for architecture, market calculations, known limitations, deployment, and progress.
- Application layout: collectors, `app/processing`, the analytics worker, and `app/api/service.py`.
- Read-only SQL against database `btis` on 2026-11-19. The statements were selects and information-schema reads. No migration, insert, or update was run.

### What the audit found

The warehouse holds 208 contiguous spec-491 blocks from 9,541,914 to 9,542,121, with an intact parent chain, 129 lifecycles, and pool reserves for 199 of those blocks. Derived research tables are empty. Spot price, fee, gamma, and quote weight columns are NULL. Details, blockers, and repair proposals are in `BTIS_READINESS.md`.

### What was written

`docs/btas/` requirements, architecture, readiness, data contracts, analytical methods, scoring model, liquidity model, API reference, dashboard, testing, roadmap, known limitations, and this file. `README.md` now points here and no longer says the schema is absent.

No application module, migration, or database row was changed.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Readiness report uses measured coverage and does not mark untested warehouse outputs as passing | Yes |
| Requirements, boundaries, contracts, and acceptance criteria are written | Yes |
| Unresolved formulas and the quote-size conflict are explicit | Yes |
| No implementation and no database modification | Yes |

## Phase 02 — Analytical data contracts, configuration, and migrations

Status: **accepted** when Phase 03 was requested.

### What was added

- Models for the eight research tables in `app/database/models/btas.py`.
- Alembic `0003_btas_contracts`, after the already-applied `0002_unobserved_block_header`. Revision `0001` now creates only its original tables, so a fresh upgrade does not build the research tables twice.
- `btas` settings: the seven approved windows, the weight table, and empty or null knobs for quote sizes, correlation minimum, alert cooldown, and schedule.
- A missing factor still cannot be stored as a score. The check constraint requires an exclusion reason when `score` is NULL, and rejects a score outside 0–100.

`market_regimes` uses an identity primary key plus two unique indexes because a global row has no lifecycle. That replaces the nullable natural key from the Phase 01 draft.

Production database `btis` was not migrated. Quote sizes stay an empty list. No score is calculated.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **29 passed in 1.99s**. No failures. The contract test upgrades `btis_test` to `0003_btas_contracts`, checks the score exclusion and the global regime uniqueness, downgrades to `0001_initial_schema`, and upgrades again. Production `btis` stayed on `0001_initial_schema`.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Upgrade and downgrade on `btis_test` | Yes |
| Existing BTIS tests still pass | Yes, 29 passed |
| Production `btis` was not migrated | Yes |

## Phase 03 — Global market and subnet analysis

Status: **accepted** when Phase 04 was requested.

### What was added

`app/analytics/market.py` writes `btas-market-v1` rows. A window is published only when one full bucket fits in the stored span. Aggregate liquidity is the sum of TAO reserves for open Alpha lifecycles, and root is omitted. One missing reserve makes that sum NULL. Spot is copied when present. Age is the difference of the as-of block and the registration block.

TAO/USD return, advancing and declining counts, executed volume, net flow, volatility, concentration, drawdown, and fundamentals stay NULL.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **33 passed in 2.08s**. No failures. The hand fixture uses reserves of 3 TAO and 7 TAO. The 5-minute overview liquidity is 10 TAO. A reserve of 99 TAO after the bucket is not included. The 15-minute and 1-hour windows on a 360-second span are unpublished. The database write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Hand-calculated fixture for one window | Yes, 3 TAO + 7 TAO = 10 TAO |
| Root excluded | Yes |
| A short history leaves the longer windows unpublished | Yes |

## Phase 04 — Technical analysis

Status: **accepted** when Phase 05 was requested.

### What was added

`app/analytics/indicators/compute.py` writes SMA and VWAP into `technical_indicators`. SMA is the mean of the last `length` finished closes, and it stays NULL until that many exist. VWAP is execution TAO divided by execution alpha for that bucket, and it stays NULL when alpha is missing or zero. EMA, RSI, MACD, Bollinger, and ATR are stored with a NULL value. A bucket that has not ended by the as-of time is omitted, and a later block does not change the earlier mean.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **36 passed in 2.63s**. No failures. The database write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| SMA and VWAP match the documented BTIS rules | Yes. Mean of 2, 4, and 6 is 4. 15 / 6 is 2.5 |
| Undefined indicators stay NULL | Yes |
| Unfinished buckets are excluded | Yes |

## Phase 05 — Capital flow and whale behavior

Status: **accepted** when Phase 06 was requested.

### What was added

`app/analytics/capital_flows/compute.py` classifies spec 491 `StakeAdded` and `StakeRemoved` events and writes `capital-flow-spec491-v1` buckets. Buy TAO is the sum of `tao_net`. Sell TAO is the sum of `tao_gross`. A removal with fee 0 beside `StakeTransferred`, `StakeMoved`, `StakeSwapped`, or `StakeAndHotkeyTransferred` is `stake_transfer` and stays out of those sums. A failed fee identity is not a trade. Relative strength is NULL when any lifecycle in the set was not scanned. The rotation count is coldkeys with a buy and a sell on different lifecycles in the bucket. That count is co-occurrence, not intent.

`app/analytics/whale_tracking/compute.py` flags `absolute_tao` and `reserve_fraction`. The configured 1000 TAO threshold does not flag the documented 3.9896 TAO buy. Percentile and price-impact thresholds are not applied.

The sell TAO amount in the fixture is constructed. The buy TAO, buy fee, and sell alpha fee identity are the documented spec 491 checks. These functions were not run against the live warehouse, which still has no classified trade rows.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **42 passed in 2.32s**. No failures. The database write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Aggregates reconcile to the classified trades | Yes |
| Transfers are not trades | Yes |
| Rotation is marked as co-occurrence rather than intent | Yes |

## Phase 06 — Liquidity and execution cost

Status: **accepted** when Phase 07 was requested.

### What was added

`app/analytics/liquidity.py` stores a runtime `sim_swap` quote as `btas-liquidity-v1`. Impact is `tao_slippage / Q`. The output column is the runtime integer, not a local balancer result. Round-trip cost stays NULL because no combination formula is specified. Root, an empty size list, and a failed quote add no row. A reserve below the thin bound keeps the quote integers and leaves impact NULL. No chain call and no submit path were added. Configured quote sizes remain empty, so a run with the current settings publishes nothing.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **45 passed in 2.89s**. No failures. The fixture uses slippage 2,000 and size 10,000, so impact is 0.2. The database write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Runtime quote fixture | Yes |
| Local balancer output is not stored as the quote | Yes |
| No submit path | Yes |

## Phase 07 — Correlation and market regime

Status: **accepted** when Phase 08 was requested.

### What was added

`app/analytics/correlation.py` correlates aligned returns, not price levels. A missing return is dropped. A block after the as-of block is ignored. Pearson and Spearman stay NULL when `correlation_min_observations` is unset or the aligned count is below that minimum, and when a series has no variation. The pair is stored with the lower lifecycle id first.

The regime row is `uncertain`. Its evidence is `{"rule": "none_configured"}`. No bullish or bearish threshold was added.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **49 passed in 4.44s**. No failures. Returns 1, 2, 3 against themselves are 1. The reversed series is -1. The database write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Pearson and Spearman on a known return series | Yes |
| Regime label cites the rule that fired | Yes. The cited rule is that none is configured |

## Phase 08 — Opportunity scoring

Status: **accepted** when Phase 09 was requested.

### What was added

`app/analytics/scoring.py` publishes `btas-score-identity-v1`. The score is `sum(weight_pct × factor_score) / 100`. The seven configured weights stay in the denominator. A NULL factor sets the score to NULL and sets `excluded_reason` to `missing:<factor>`. Root and any lifecycle that is not `alpha_amm` are excluded with `not_alpha_amm`. Rank 1 is the highest score. A tie breaks by lifecycle id. An excluded row has no rank.

This version does not turn a reserve, a flow, or a return into a factor score. The caller supplies the 0–100 factors. A warehouse run still has no factor scores to supply, so it publishes no live score.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **53 passed in 2.56s**. No failures. Capital flow at 100 and the other six factors at 0 score 25. The database write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| The weight identity holds | Yes |
| A missing factor excludes the row and does not rescale weights | Yes |
| Ranks are deterministic | Yes |

## Phase 09 — API and alerts

Status: **accepted** when Phase 10 was requested.

### What was added

`app/api/app.py` adds the research GET routes on the existing error document. `consistent=true` with no `analytics_%` checkpoint returns 503 `not_ready`. A dataset with no checkpoint returns 409 `coverage_gap`. A covered dataset with no rows returns an empty list. An unknown sort returns 400 `invalid_argument`. A missing lifecycle returns 404 `not_found`. Rao values are JSON strings. Rankings omit excluded scores. The detail route still returns the exclusion.

`app/analytics/alerts.py` writes `analysis_alerts` only. A second row inside an explicit cooldown is not inserted. When the caller omits the cooldown, the default call does not invent a duration: it refuses a second copy only while the latest row for that key is open. Telegram delivery was added later, stays off by default, and does not run inside `record_alert`. No chain call was added.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **55 passed, 1 warning in 3.00s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed. The database writes roll back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| New routes use the existing error document and reader role | Yes |
| Duplicate alerts inside cooldown do not insert | Yes. A 30-second repeat inside a 60-second cooldown is not stored |

## Phase 10 — Dashboard

Status: **accepted** when Phase 11 was requested.

### What was added

`/dashboard` renders HTML from the FastAPI process. The filter form is GET. The only control is **Apply filters**. There is no POST and no transaction control. A page with no `analytics_%` checkpoint returns 503 and the `not_ready` error document. A checkpoint with no rows says the dataset is covered and empty. The overview shows the UTC bucket, the as-of block, the rao amount, and whether the row is observed. Times are converted to UTC. Spot candles and executed-trade candles are separate tables. The anomalies section includes the sentence “Research signals. Not trading instructions.”

The page was opened in a browser at `127.0.0.1:8765` against the test database. The covered overview, the empty flow section, and the anomaly label rendered. The temporary rows were removed afterward. The live warehouse was not used, because its schema does not yet have these tables.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **56 passed, 1 warning in 3.10s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed. The database writes in the test roll back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Localhost only | Yes. The page is a route on this app |
| Empty, error, and covered states | Yes |
| No execution control | Yes |

## Phase 11 — Schedule and performance

Status: **accepted** when Phase 12 was requested.

### What was added

`app/analytics/schedule.py` advances stream `btas_analysis` up to the block already stored on `live_blocks`. A stop after two blocks leaves the analysis checkpoint at 2. The next pass continues at 3 and finishes at 5. `live_blocks` is read at the start and checked at the end. The pass does not write it, including when the ingestion height is behind the analysis checkpoint.

Each pass writes a `system_health` row for process `analytics`. The committed height, lag, and RSS are the measurements from that pass. CPU ratio stays NULL. `schedule_seconds` is still unset, so `btis-analytics` does not open the database and does not sleep. No chain call was added.

### Tests

Command, from the repository root, with `PYTHONPATH` set to that root, the test database URL exported, and without the live flag:

```text
BTIS/.venv/bin/pytest
```

Result: **57 passed, 1 warning in 3.15s**. No failures. The warning is the existing Starlette note that `httpx2` is not installed. The database write rolls back.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Analysis checkpoint recovers after a forced stop | Yes |
| Ingestion checkpoint does not move backward | Yes |
| Budgets recorded from the run | Yes. Height, lag, RSS, and elapsed seconds come from the pass |

## Phase 12 — Point-in-time handoff

Status: **accepted**. The export is read-only. `execution_enabled` stays false.

### What was added

`python -m app.workers.handoff --as-of-block N --output exports/btas` reads `opportunity_scores` and `score_components` with `as_of_block <= N` and writes CSV, Parquet, and `manifest.json`. The manifest names the score versions, `config_version` `btas-handoff-v1`, the block and time range, row counts, coverage, and SHA-256 checksums of the two files. A later score is not in an earlier cutoff, and writing that later score does not change a file already written for the earlier cutoff. The session is `READ ONLY` and is rolled back. `exports/` is gitignored. `make handoff AS_OF=N` runs the same command. PyArrow was already a dependency.

### Exit criteria

| Criterion | Met |
| --- | --- |
| CSV and Parquet plus manifest and coverage | Yes |
| A score of 25 at block 10 stays 25 after a score of 99 at block 11 | Yes |
| Read-only | Yes |

## Telegram delivery

Status: **accepted**. `execution_enabled` stays false. `btas.alerts.telegram.enabled` stays false in `config/base.yaml`.

`app/analytics/telegram.py` reads open `analysis_alerts` after an analytics commit and calls Telegram `sendMessage` when delivery is enabled. The token and chat id are `BTIS_TELEGRAM_BOT_TOKEN` and `BTIS_TELEGRAM_CHAT_ID`. `btas.alert_cooldown_seconds` is 3600. `btis.alert_deliveries` (revision `0345_telegram_delivery`, parent `0344_indicator_version`) records `sent` so a restart does not send the same row again. A failed send retries on a later pass, at most 3 times, and does not fail the analytics pass or the live collector. `make telegram-test` sends one test message. Setup is in `docs/btas/TELEGRAM.md`.
