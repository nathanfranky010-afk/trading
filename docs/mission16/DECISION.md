# Mission 16 decision

`decide` in `app/backtesting/certification.py` reads the stored critical certification rows at `m16-decision-v1`. `execution_enabled` stays false. No paper account is opened.

A critical row that is still `NOT_EVALUATED` makes the decision `FAIL`. On the stored readings the decision is also `FAIL`. Chain continuity, runtime compatibility, the signal trace, the governance gate, and the paper experiment are `FAIL`. Recovery is `CONDITIONAL`. Freshness is `FAIL`. The fee identity, the empty ledger, and signing isolation are `PASS`, so they are not blockers. The evidence ends with `live execution is not authorized`. A second call returns the same row.

Fourteen Mission 16 tests passed, including the isolation scan, and the certification rows were rolled back. `btis_test` stays revision `0037_certification_requirements`. The chain gap remains 5,637 blocks. Job 109 stays paused at cursor 9,543,714.

Controlled paper trading is `FAIL`. This decision does not authorize live execution.
