# Mission 14 acceptance

Recorded on 2026-11-22 from `btis_test`, revision `0036_monitoring_lifecycles`. The acceptance run was 24 tests, all passed. No production migration. The collector was not started. `execution_enabled` stays false. No paper account and no dry-run order were left stored.

Command: `.venv/bin/python -m pytest` on the eight Mission 14 tests, the eight Mission 13 tests, `tests/test_mission12_promotion.py`, `tests/test_mission12_page.py`, and `tests/test_mission10_isolation.py`, with `--override-ini addopts= -q --tb=line`. Result: 24 passed in 33.21s.

The version assertions that named an earlier revision now expect `0036_monitoring_lifecycles`. The behavior checks are unchanged. Schema tests that still expect revision `0005` were not run.

## Criteria

| Criterion | Result |
| --- | --- |
| Baselines are versioned and immutable | Met. `m14-baseline-v1` stores `INSUFFICIENT_DATA`. A second freeze returns the same row. Run 82 is not copied. |
| Paper accounting reconciles before evaluation | Met. The journal is empty, so the evaluation stays `INSUFFICIENT_DATA`. A non-empty journal is refused. |
| Drift methods address sample size | Met. Fewer than 2 closed trades stays `INSUFFICIENT_DATA`. CUSUM stays `unavailable`. |
| Stale observations do not approve a strategy | Met. Quality is `data_quality`. The regime gate still needs 289 closed five-minute buckets. Analytics lag is 2,904 blocks. No regime label is stored. |
| Risk reductions flow through BTRS | Met. The action is `block`. `r` and `d` stay unset. The stored buy is `missing_expiry`. A buy that reaches the budget line is `risk_budget_not_configured`. No paper fill was posted. |
| Suspended strategies cannot open a new paper position | Met. The stored states are `CANDIDATE` and, for `momentum`, `SUSPENDED`. Reactivation is refused. A suspended name opens no position. |
| Exposure increases require explicit approval | Met. `reactivate` raises `approval`. `PAPER_ACTIVE` is not written. The twelve strategies stay `RESEARCH`. |
| Decisions and incidents are auditable | Met. The stale checkpoint opens one warning, `analytics_checkpoint_behind`. An insufficient drift sample opens no drift incident. A second call inserts nothing. |
| The dashboard shows only stored evidence | Met. An empty monitor says `No stored monitor.` A stored reading shows `INSUFFICIENT_DATA`, the lag, the block, `CANDIDATE`, and the open warning. A missing return stays withheld. POST is refused. |
| `execution_enabled` stays false | Met. The isolation scan passed. |

## What remains refused

No reference P&L is stored. No drift incident is open. No paper account is open. The monitoring, research, and portfolio tables were rolled back and are empty. The two stored `buy_and_hold` simulations and the six quotes remain. Operational incidents are 0. Live execution is not implemented.

Mission 15 is strategy governance, experiment reproducibility, and paper-trading promotion gates. It starts when its specification is supplied.
