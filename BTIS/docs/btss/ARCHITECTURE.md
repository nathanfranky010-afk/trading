# BTSS architecture

Proposed only. Phase 01 adds no package.

```text
BTIS facts → BTAS derived rows → read-only adapter
  → eligibility → strategy registry → one strategy
  → regime filter → signal fusion → signal lifecycle
  → schema btss → read-only API
```

BTBS later calls the same `evaluate` function with a historical clock and a synthetic portfolio. It does not reimplement the rules.

## Where code would live

The repository already uses root `app/`. A later phase adds `app/strategy/` for the registry, eligibility, and signal lifecycle, and reads through functions that accept a session. It does not add a second FastAPI process. Routes, when approved, join the existing app on `127.0.0.1`.

The working tree does not contain the chain reader. `HEAD` still has `BTIS/app/blockchain/sdk.py` and the collectors, and `git status` shows those files deleted. Phase 01 does not restore them. Quote-dependent strategies stay blocked until that reader is present and approved for read-only `sim_swap` calls.

## Evaluation boundary

`evaluate(context)` must not open a socket, read the wall clock, write the database, or submit a transaction. The caller injects the clock and the snapshots. The same inputs produce the same decision id.

A strategy exposes `validate_config`, `required_features`, `evaluate`, and `explain`. One strategy error is stored on that run and does not roll back another strategy's committed signals.

## What is not built

No worker loop. `schedule_seconds` is unset, and `btis-analytics` still returns after the config check. No ML model. No dashboard page for signals.
