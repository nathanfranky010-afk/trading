# Mission 22 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0092_research_recoveries`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

The example release manifest in the specification is an illustration. It is not stored configuration. Virtual capital stays empty. A stored zero is not an approved allocation.

## Inventory

| System | Stored state | What a paper release can use |
| --- | --- | --- |
| BTIS | 10,923 blocks, 9,541,914 through 9,558,473. Job 109 is `paused` at cursor 9,543,714. One gap of 5,637 blocks after 9,543,713. | The stored blocks. The chain is not continuous. |
| BTAS | Candle checkpoint 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. Regime rows 0. | Candles through the checkpoint. No regime feature is stored. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve versions, every code hash `0`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. | The four coded rules. No digest and no validated strategy. |
| BTBS | Research campaigns, candidates, datasets, hypotheses, and certification results are 0. `btbs.paper_releases` does not exist. Runs 80 and 82 remain the stored backtests. | No packaged release and no accepted research dataset. |
| BTRS | 0 policies and 0 decisions. `r` and `d` are unset. | The fail-closed decision path. No stored approval. |
| BTPS | 0 accounts and 0 journal entries. | No shadow, canary, or active paper book. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run order. |

`btbs.governance_versions` is absent. Recomputing the Mission 16 decision stays `FAIL`. systemd unit files exist under `deployment/systemd/` and are not installed. The paper worker does not take an advisory lock. `open_account` is not gated by governance. `reactivate` raises `approval`.

## Missions 12–21

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Dataset rejection on a gap and a sealed-holdout search. `cross_subnet` stays false. | Research datasets, trials, and folds are 0. |
| 13–14 | Cash books, allocation, and monitoring. `PAPER_ACTIVE` is allowed by a check and is not written. | No book and no monitor row are committed. |
| 15 | The governance audit only. | `reactivate` raises `approval`. |
| 16 | Certification through `decide`. | The decision is `FAIL`. |
| 17 | Operational review, a refused promotion, and rollback recorded as unavailable. | Those committed rows are empty. |
| 18–20 | Portfolio, stress, and regime readings, all fail-closed when recomputed. | Those committed rows are empty. |
| 21 | An unauthorized campaign, unbound templates, an empty budget, and a refused promotion. Recovery is `NOT_EVALUATED`. | Those committed rows are empty. |

## Root causes

1. No research campaign is authorized, and no candidate row is stored. A release cannot bind a verified campaign.
2. Every strategy code hash is `0`. A package digest cannot be verified by replay.
3. The research window includes the 5,637-block gap, so an accepted dataset does not exist. Out-of-sample evidence is absent.
4. No governance table exists, so there is no human release approval and no approver to separate from research.
5. The Mission 16 decision is `FAIL`. Certification results are not left committed. A paper approval cannot inherit a pass.
6. Risk policy `r` and `d` are unset. No virtual capital or exposure limit has been approved. The illustration’s zero capital is not an approval.
7. Paper accounts are 0. There is no active book for a shadow run to leave unchanged, and no account to suspend.
8. Job 109 is the archive reader for the gap. A destructive restart or fault injection against it is outside this mission.
9. `open_account` can still be called by older promotion code when that code’s own checks pass. This mission does not call it and does not wrap it.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0092_research_recoveries`. `execution_enabled` stays false. No signer is added. Production is not migrated. systemd is not installed. Job 109 is not restarted and not killed. No worker is started. `open_account` is not called. No strategy becomes `VALIDATED`. No virtual capital, exposure, or timeout is invented. Run 82 is not a release result. BTRS is not bypassed.

Phase 02 records one release request at `m22-release-v1`. The state is `REJECTED`. No package is built. The source revision stays empty because every code hash is `0`. Research campaigns are 0. `btbs.governance_versions` is absent. Virtual capital and exposure stay empty. The fingerprint records that refusal. A second call returns the same row.

Phase 03 records evidence as `ineligible`. Accepted datasets are 0. The holdout is not searched. `cross_subnet` stays false. No significance is stored. Run 82 is not deployment evidence. A second call returns the same row.

Phase 04 records release approval as `refused`. `reactivate` raises `approval`. The Mission 16 decision stays `FAIL`. No strategy is activated and no approving risk decision is written. Research does not approve its own release. A second call returns the same row.

Phase 05 records preflight as `FAIL`. The chain gap, the missing spec-493 upgrade row, the 2,904-block analytics lag, the paused archive job, the unverifiable code hash, and the certification decision are the stored reasons. No worker is started. A second call returns the same row.

Phase 06 records shadow deployment as `not_opened`. Paper accounts are 0 before and after. No account is opened, so no active book is changed. A second call returns the same row.

Phase 07 records canary deployment as `refused`. No separate canary approval is stored. Virtual capital and exposure stay empty. No account is opened. A second call returns the same row.

Phase 08 records activation as `refused`. The release is still `REJECTED`, governance is still absent, and the certification decision is still `FAIL`. No paper account is opened. A second call returns the same row.

Phase 09 records continuous validation as `NOT_EVALUATED`. No release is active. The journal is empty. Run 82 is not a drift result. A second call returns the same row.

Phase 10 records suspension as `not_transitioned`. Nothing is active. Rollback does not restore a release, because no approved release exists. `reactivate` still raises `approval`. A second call returns the same row.

Phase 11 records the lifecycle as the single `REJECTED` request. `DRAFT`, `PACKAGED`, `VERIFIED`, `APPROVED`, `SHADOW`, `CANARY`, `ACTIVE_PAPER`, `SUSPENDED`, `ROLLED_BACK`, `REVOKED`, and `EXPIRED` are not written. Job 109’s cursor and status are unchanged. A second call returns the same row.

Phase 12 records reliability as `NOT_EVALUATED`. No worker is killed, no checkpoint is deleted, and no fault is injected. A second call returns the same row.

Phase 13 adds a read-only Release section on `/btbs`. An empty section says `No stored paper release.` A stored section shows `REJECTED`, `ineligible`, `refused`, `FAIL`, `not_opened`, `NOT_EVALUATED`, and `not_transitioned`. POST stays 405. The research server is restarted only so that section can load.

Phase 14 records the security reading from the existing isolation scan and the Mission 16 decision. `execution_enabled` stays false. Evidence must not contain `://`. Governance stays absent. A second call returns the same row.

Phase 15 runs the Mission 22 tests with the Mission 16 decision tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/paper_release.py` and `btbs.paper_releases` as the next revision after `0092_research_recoveries`. Later phases add evidence, approval, preflight, shadow, canary, activation, validation, suspension, lifecycle, reliability, and security rows on `ResearchTables`. The simulations page gains a read-only section. `app/paper/account.py` is not wrapped. `app/backtesting/lifecycle.py` is not rewritten.

## Release manifest

The stored manifest is the refusal: rule version, rejected state, absent campaign, unverifiable code hash, absent governance, empty capital, empty exposure, and `execution_enabled` false. Its fingerprint is the sha256 of that refusal. It is not a content hash of a built package, and it is not a replay.

## Governance and certification

Research authorization and paper activation stay separate. This plan grants neither. `decide` stays the Mission 16 rule. Approval and activation call `reactivate` and require the `approval` refusal. They do not call `promote` or `open_account`. A release row cannot set `execution_enabled` true and cannot write an `APPROVE` risk decision.

## Shadow and canary

Shadow and canary each require an account that this plan does not open. The account count is checked before and after the write. Canary capital and exposure stay empty. A canary refusal does not become an activation.

## Rollback

There is no approved prior release to restore. Suspension stays `not_transitioned`. `reactivate` stays refused. Job 109 is read and left paused. No checkpoint is deleted.

## Acceptance criteria for the proposed phases

- The release is `REJECTED`, the code hash is unverifiable, and capital stays empty.
- Evidence stays ineligible, approval stays refused, and the Mission 16 decision stays `FAIL`.
- Preflight stays `FAIL`. Shadow stays unopened. Canary and activation stay refused.
- Validation and reliability stay `NOT_EVALUATED`. Suspension does not restore a release.
- Strategy statuses stay `RESEARCH`. Paper accounts stay 0. Job 109 stays paused at cursor 9,543,714.
- The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 22 tests, the eleven Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still raises `rejected dataset` and is not rewritten.

Mission 23 is not started.
