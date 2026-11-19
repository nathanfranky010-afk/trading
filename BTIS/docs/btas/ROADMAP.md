# BTAS roadmap

One phase at a time. Each phase starts only after you approve it. Phase 01 is the design. Later phases also need the repairs in `BTIS_READINESS.md` before their outputs can be published. A phase may still land schema and code behind feature flags while a repair is open, and it may not fill missing data with zeros.

| Phase | Deliverable | Acceptance before it can be called done |
| --- | --- | --- |
| 01 | This document set | Measured audit, boundaries, unresolved formulas listed, no application change, no database write |
| 02 | Contracts, config, migrations | Upgrade and downgrade on `btis_test`. Existing BTIS tests still pass. Production `btis` is not migrated unless you ask |
| 03 | Global and subnet analysis | Hand-calculated fixture for one window. Root excluded. A short history leaves the longer windows NULL |
| 04 | Technical analysis | SMA and VWAP match BTIS. Undefined indicators stay NULL. Unfinished buckets are excluded |
| 05 | Flows and whales | Aggregates reconcile to `market_transactions`. Transfers are not trades. Rotation is marked inferred |
| 06 | Liquidity quotes | Runtime quote fixture. Local balancer output is not stored as the quote. No submit path |
| 07 | Correlation and regime | Pearson and Spearman on a known return series. Regime label cites the rule that fired |
| 08 | Scores | The weight identity holds. A missing factor excludes the row and does not rescale weights. Ranks are deterministic |
| 09 | API and alerts | New routes use the existing error document and reader role. Duplicate alerts inside cooldown do not insert |
| 10 | Dashboard | Localhost only. Empty, error, and covered states. No execution control |
| 11 | Schedule and performance | Analysis checkpoint recovers after a forced stop. Ingestion checkpoint does not move backward during the analytics run. Budgets recorded from the run |
| 12 | Handoff | Point-in-time CSV and Parquet with manifest and coverage. Future-row perturbation leaves past scores unchanged |

BTSS, BTBS, BTRS, BTPS, and BTES are later missions. They are not phases of this work.
