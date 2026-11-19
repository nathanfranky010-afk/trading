# BTAS roadmap

One phase at a time. Each phase starts only after you approve it. Phase 01 is the design. Later phases also need the repairs in `BTIS_READINESS.md` before their outputs can be published. A phase may still land schema and code behind feature flags while a repair is open, and it may not fill missing data with zeros.

| Phase | Deliverable | Acceptance before it can be called done |
| --- | --- | --- |
| 01 | This document set | Accepted when Phase 02 was requested |
| 02 | Contracts, config, migrations | Accepted when Phase 03 was requested |
| 03 | Global and subnet analysis | Accepted when Phase 04 was requested |
| 04 | Technical analysis | Accepted when Phase 05 was requested |
| 05 | Flows and whales | Accepted when Phase 06 was requested |
| 06 | Liquidity quotes | Accepted when Phase 07 was requested |
| 07 | Correlation and regime | Submitted. Returns of 1, 2, 3 correlate at 1 and the reverse at -1. The regime label is uncertain because no rule is configured |
| 08 | Scores | The weight identity holds. A missing factor excludes the row and does not rescale weights. Ranks are deterministic |
| 09 | API and alerts | New routes use the existing error document and reader role. Duplicate alerts inside cooldown do not insert |
| 10 | Dashboard | Localhost only. Empty, error, and covered states. No execution control |
| 11 | Schedule and performance | Analysis checkpoint recovers after a forced stop. Ingestion checkpoint does not move backward during the analytics run. Budgets recorded from the run |
| 12 | Handoff | Point-in-time CSV and Parquet with manifest and coverage. Future-row perturbation leaves past scores unchanged |

BTSS, BTBS, BTRS, BTPS, and BTES are later missions. They are not phases of this work.
