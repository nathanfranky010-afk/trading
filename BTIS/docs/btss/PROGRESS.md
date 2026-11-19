# BTSS progress

## Phase 01 — BTIS and BTAS readiness audit

Status: **waiting for approval** before Phase 02. No strategy code, migration, or signal row was added.

### What was inspected

- Mission specification `/home/nathan/Downloads/BTSS_Cursor_Prompt.md`.
- Working tree on branch `main` at `c94b2a0`. `git status` shows 120 deletions and one `.gitignore` modification. Those deletions remove the `BTIS/app` collector, chain reader, and processing libraries that `HEAD` still contains. The root `app/` tree is the code the current tests import.
- Read-only SQL against database `btis` with the reader role on 2026-11-19. The migrate role was used only to read `alembic_version`. Production was not migrated.
- `docs/MARKET_CALCULATIONS.md`, the BTAS modules under `app/analytics/`, and `BTIS/docs/btas/PROGRESS.md`.

### Warehouse, measured

| Fact | Value |
| --- | --- |
| Alembic revision on `btis` | `0001_initial_schema` |
| Alembic revision on `btis_test` | `0003_btas_contracts` |
| Blocks | 208, numbers 9,541,914–9,542,121, spec 491 only, 0 null parents |
| Block times | 2026-11-19 11:45:24 through 12:26:48 America/New_York |
| Checkpoint | `live_blocks` = 9,542,121. No `analytics_%` or `btas_analysis` row |
| Lifecycles | 128 `alpha_amm`, 1 `root`, 0 ended |
| Root | netuid 0, mechanism 0, `registered_at_block` 0 |
| Pool snapshots | 25,671 rows, 199 blocks, 129 lifecycles, blocks 9,541,923–9,542,121 |
| Filled pool fields | reserves, emissions, volume counter, moving-price bits, `dynamic_info` |
| NULL on every pool row | `spot_price_rao`, `fee_rate`, `gamma_price_bits`, `quote_weight_bits` |
| Subnet snapshots | 387 rows, blocks 9,541,922–9,541,948 only |
| Stake events, unclassified | StakeAdded 376, StakeRemoved 412, StakeTransferred 120, StakeSwapped 19, StakeMoved 16, StakeAndHotkeyTransferred 9, Transfer 1,567 |
| Empty derived tables | `market_transactions`, `market_candles`, `capital_flows`, `whale_events`, `technical_indicators`, `alpha_price_history`, `tao_price_history`, `trading_features`, `market_anomalies` |

BTAS tables from revision `0003` are present on `btis_test` and absent from production `btis`. The analytics functions were exercised with fixtures. They have not been run on this warehouse.

### Tests

No new test. Phase 01 does not add behavior to test. The last recorded root-suite result, from the BTAS handoff, is **58 passed, 1 warning in 4.61s**. That run is not a BTSS test.

### Exit criteria

| Criterion | Met |
| --- | --- |
| Actual interfaces, coverage, and blockers documented | Yes |
| No strategy implementation | Yes |
| No production migration and no live order path | Yes |

### Decision needed

Approve Phase 02 to write the architecture contracts into code types, or leave BTSS as this document set. Strategy evaluation stays blocked until spot or execution prices, classified trades, and runtime quotes exist for a window long enough for the requested lookbacks.
