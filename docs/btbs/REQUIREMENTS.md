# Requirements

Phase 01 recorded constraints. It did not write a build specification.

BTBS, when a later phase is approved, is a research simulation. It does not sign, store keys, submit extrinsics, or move real funds. Backtested numbers are not guaranteed profits.

Inputs come from stored BTIS observations, BTAS features that were available at the clock, and BTSS decisions from `evaluate`. BTBS does not copy those modules and does not overwrite their tables.

Accounting uses integer rao. A missing observation stays NULL. The current warehouse does not meet the data requirement for a performance study. See `HISTORICAL_COVERAGE.md`.
