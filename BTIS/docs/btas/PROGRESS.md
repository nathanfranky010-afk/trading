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

Status: **waiting for approval** before Phase 03.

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

### Decision needed

Approve Phase 03 to compute global and subnet analysis for windows the warehouse can cover, or leave those calculations unwritten. Spot, trades, and TAO/USD are still empty, so published metrics for those inputs stay NULL.
