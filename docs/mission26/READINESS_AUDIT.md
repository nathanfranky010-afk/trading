# Mission 26 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0140_qa_governance`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

There is no correlation ID, trace ID, or span ID column. There is no observability module for research workflows. Missing telemetry stays unknown. A healthy status is not stored for a workflow that has no measurement.

## Inventory

| System | Stored state | What observability can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,787, 493 = 9,064. No upgrade row reaches spec 493. Blocks 9,549,410–9,549,412 labeled 493: 3. Job 109 is `paused` at cursor 9,544,050. Checkpoint `backfill_109` is 9,544,049. One gap of 5,301 blocks after 9,544,049. No stored block has spec 494. Operational incidents are 0. | The stored blocks, the measured gap, and the paused job. Parent-hash checks join only adjacent stored numbers, so the gap does not appear as a mismatched parent. |
| BTAS | Candle checkpoint 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. Regime rows 0. Correlation rows 0. | The existing lag alert constant is 10 blocks in `app/monitoring/health.py`. The measured lag is 2,904. |
| BTSS | Twelve strategies, all `RESEARCH`. Every code hash is `0`. 1,536 signals, all `UNVALIDATED`. | Unvalidated signal rows. No replayable digest. |
| BTBS | Campaigns, datasets, certification results, paper releases, agent contracts, and quality-governance rows are 0. Runs 80 and 82 remain completed `buy_and_hold` backtests. | Two stored simulations. No committed research trace. |
| BTRS | 0 policies and 0 decisions. | The fail-closed decision path. A diagnostic recommendation cannot write `APPROVE`. |
| BTPS | 0 accounts and 0 fills. | No simulated fill and no ledger to reconcile. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run fill and no chain fill. |

`app/monitoring/health.py` defines `HEARTBEAT_STALE` as 90 seconds, `CHECKPOINT_STALL` as 3 minutes, and `LAG_ALERT_BLOCKS` as 10. `app/monitoring/freshness.py` checks parent hashes and chain freshness. `app/monitoring/incidents.py` can store a warning or critical incident whose action text tells the operator to read the stored row. `health.check` does not call `incidents.record`. No PostgreSQL column is named `correlation_id`, `trace_id`, or `span_id`.

`btbs.governance_versions` is absent. One `auth.users` row has role `admin`. systemd unit files exist under `deployment/systemd/` and are not installed. `open_account` is not gated by governance. `reactivate` raises `approval`. Runbooks exist under `docs/`, and this plan does not rewrite them.

## Missions 12–25

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Dataset rejection on a gap, a sealed holdout, and `cross_subnet` hardcoded false. | Research datasets are 0. |
| 13–14 | Empty-ledger attribution and monitoring. | Those committed rows are empty. |
| 15 | The governance audit only. | `reactivate` raises `approval`. |
| 16 | Certification through `decide`. The blockers remain the gap, the missing spec-493 upgrade, the mislabeled blocks, `missing_expiry`, absent governance, conditional recovery, freshness lag 2,904, and the unopened paper experiment. | The decision path stays `FAIL` when recomputed. Certification rows are 0. |
| 17–20 | Operations, portfolio, stress, and regime readings, fail-closed when recomputed. | Those committed rows are empty. |
| 21 | An unauthorized campaign, an empty budget, and a refused promotion. | Those committed rows are empty. |
| 22 | A rejected release. | Those committed rows are empty. |
| 23 | Learning that does not authorize a release. | Those committed rows are empty. |
| 24 | Twelve fail-closed agent readings. Reliability recorded no fault injection. | Those committed rows are empty. |
| 25 | Quality contracts through a failed governance reading. `CERTIFIED` stays unwritten. | Those committed rows are empty. Governance stays `FAIL` when recomputed. |

## Root causes

1. No correlation ID, trace, or span is stored. A workflow cannot be joined from a block to a signal, a risk decision, a paper fill, or a certification row.
2. The chain has one gap of 5,301 blocks after 9,544,049. The parent-hash check does not see that gap. Job 109 stays paused at cursor 9,544,050. The stored job error marker is `historical_references`. Spec 494 is outside the parser suite.
3. Analytics checkpoints are 2,904 blocks behind live block 9,558,473. That exceeds the existing lag alert of 10 blocks. Regime and correlation rows are 0.
4. Every code hash is `0`. An artifact cannot be tied to a replayable digest.
5. Paper accounts, fills, orders, and BTRS decisions are 0. There is no ledger to reconcile and no simulated fill to distinguish from a chain fill.
6. Research campaigns, agent rows, quality rows, and certification results are 0. An empty table is unknown, not healthy.
7. `btbs.governance_versions` is absent. One admin exists. A recovery action has no second approver.
8. The Mission 16 decision is `FAIL` when recomputed, the Mission 22 release is `REJECTED` when recomputed, and Mission 25 governance is `FAIL` when recomputed. A diagnosis cannot inherit a pass.
9. `open_account` can still be called by older promotion code when that code’s own checks pass. This mission does not call it and does not wrap it.
10. No SLO target, error budget, retention period, sampling rate, or resource budget is stored beyond the three existing alert constants. This plan does not invent one.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0140_qa_governance`. The module is `app/backtesting/observability.py`. No agent framework is imported. `execution_enabled` stays false. No signer is added. Production is not migrated. systemd is not installed. Job 109 is not restarted and not killed. No checkpoint is deleted. No fault is injected. `open_account`, `promote`, `bind`, `collect`, and `incidents.record` are not called. No strategy becomes `VALIDATED`. No correlation ID, trace link, probability, confidence, SLO target, error budget, timeout, or retention period is invented. BTRS, Mission 16 certification, the Mission 22 release, and Mission 25 governance stay in control. Log text and page text stay data.

Phase 02 records telemetry at `m26-telemetry-v1`. The state is `unknown`. Correlation IDs, traces, and spans are 0. Event, observation, and availability times stay empty. Retention and resource limits stay empty. A second call returns the same row.

Phase 03 records workflow tracing at `m26-trace-v1`. The state is `unverified`. Parent and child links are 0. No missing link is fabricated. A second call returns the same row.

Phase 04 records chain and pipeline health at `m26-chain-v1`. The state is `FAIL`. The measured gap is 5,301 blocks after 9,544,049. The measured analytics lag is 2,904 blocks, which is above the existing alert of 10. No spec-494 block is fabricated. The job stays paused. A second call returns the same row.

Phase 05 records research and agent observability at `m26-research-v1`. The state is `NOT_EVALUATED`. Campaigns, agent rows, and certification rows are 0. The reading does not change a scientific conclusion. A second call returns the same row.

Phase 06 records risk and paper observability at `m26-paper-v1`. The state is `NOT_EVALUATED`. BTRS decisions, paper accounts, fills, and orders are 0. An empty ledger is not reported as execution quality. A second call returns the same row.

Phase 07 records anomaly detection at `m26-anomaly-v1`. The state is `observed`. The observed facts are the gap and the lag above 10 blocks. No change-point statistic is stored. No containment action is run. A second call returns the same row.

Phase 08 records cause analysis at `m26-cause-v1`. The state is `hypothesized`. The confirmed cause stays empty. The gap stays an observation. The job’s stored error marker stays `historical_references`. Spec 494 is not written into that marker. Contradictory evidence stays. Confidence stays empty. A second call returns the same row.

Phase 09 records impact at `m26-impact-v1`. The state is `unresolved`. The affected scope is the archive gap and the analytics lag. Paper accounts stay 0, so no paper workflow is interrupted. A second call returns the same row.

Phase 10 records recovery at `m26-recovery-v1`. The state is `not_authorized`. The recommendation is text. `reactivate` raises `approval`. Job 109 stays paused. No repair is run. A second call returns the same row.

Phase 11 records service levels at `m26-slo-v1`. The state is `NOT_EVALUATED`. The existing constants 90 seconds, 3 minutes, and 10 blocks are cited as already stored in code. New objectives and error budgets stay empty. A second call returns the same row.

Phase 12 adds a read-only Observability section on `/btbs`. An empty section says `No stored observability.` A stored section shows `unknown`, `unverified`, `FAIL`, `NOT_EVALUATED`, `observed`, `hypothesized`, `unresolved`, and `not_authorized`. POST stays 405. The research server is restarted only so that section can load.

Phase 13 records security monitoring at `m26-security-v1`. The state is `refused`. The signing scan is the isolation evidence. Evidence must not contain `://` or a credential. No tool is granted. A second call returns the same row.

Phase 14 records resilience at `m26-resilience-v1`. The state is `NOT_EVALUATED`. No worker is stopped. No checkpoint is deleted. No fault is injected. Job 109 stays paused. A second call returns the same row.

Phase 15 runs the Mission 26 tests with the Mission 16 certification tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions in the Mission 13 through 26 tests are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/observability.py` and `btbs.telemetry_contracts` as the next revision after `0140_qa_governance`. Later phases add trace, chain, research, paper, anomaly, cause, impact, recovery, service-level, security, and resilience rows on `ResearchTables`. The simulations page gains a read-only section. `app/monitoring/health.py`, `app/monitoring/incidents.py`, `app/paper/account.py`, `app/backtesting/lifecycle.py`, `app/risk/`, `app/blockchain/`, and the archive worker are not rewritten.

## Telemetry contract

A telemetry row names the component, the rule version, and the absence of a correlation ID. Event time, observation time, and availability time stay empty. A missing timestamp is unknown. Redaction keeps URLs and credentials out of the evidence text. Retention and sampling stay empty.

## Integrity monitoring

Chain health stores the measured gap and the measured lag. It cites `LAG_ALERT_BLOCKS` of 10 and does not replace that constant. Research monitoring stores the empty campaign, agent, and certification counts. Paper monitoring stores the empty decision, account, fill, and order counts. Run 82 is not copied into an execution-quality claim.

## Causes and evidence

The gap is an observation. The paused cursor and the `historical_references` marker are observations. A hypothesis may name them together. The confirmed-cause field stays empty. Confidence stays empty. No hypothesis is promoted because another row agrees with it.

## Recovery and authority

Recovery text does not resume job 109, open an account, or write `APPROVE`. `reactivate` stays refused. BTRS stays authoritative. Mission 16 stays `FAIL` when recomputed. Mission 25 governance stays `FAIL` when recomputed. One admin is not recorded as a second approver.

## Reliability and security

Resilience reads the job and the checkpoint count, then leaves both unchanged. Security uses the existing signing scan. No secret is written. No fault is injected into the archive cursor. The research server is restarted only for the Phase 12 page section.

## Acceptance criteria

- Telemetry stays `unknown`. Trace links stay 0. Event, observation, and availability times stay empty.
- Chain health stays `FAIL` while the gap of 5,301 blocks after 9,544,049 and the lag of 2,904 blocks remain.
- Research and paper monitoring stay `NOT_EVALUATED`. Counts of campaigns, decisions, accounts, fills, and orders stay 0.
- The anomaly stays `observed`. The cause stays `hypothesized`. The confirmed cause stays empty.
- Impact stays `unresolved`. Recovery stays `not_authorized`. Service levels stay `NOT_EVALUATED`. New objectives stay empty.
- Security stays `refused`. Resilience stays `NOT_EVALUATED`. Job 109 stays paused at cursor 9,544,050.
- Strategy statuses stay `RESEARCH`. `execution_enabled` stays false. The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 26 tests, the Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still uses the gapped window and is not rewritten.

Mission 27 is not started.
