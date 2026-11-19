# BTAS progress

## Phase 01 — BTIS readiness audit, requirements, and architecture

Status: **waiting for approval** before Phase 02.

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

### Decision needed

Approve Phase 02 to add the analytical tables and configuration on `btis_test`, or hold while the BTIS repairs in the readiness report are scheduled. Phase 02 still would not publish scores. The repairs that fill spot, trades, and TAO/USD are separate approvals because they write warehouse data and, for spot and history, read the chain.
