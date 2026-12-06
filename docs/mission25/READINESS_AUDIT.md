Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0128_agent_reliability`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

There is no quality-assurance module, no agent benchmark suite, and no certification package. Mission 24 records twelve fail-closed agent readings in code. Those committed rows are 0. A quality score is not stored, because no measurement supports one.

## Inventory

| System | Stored state | What QA can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,787, 493 = 9,064. One upgrade row, 491 to 492. No upgrade row reaches spec 493. Blocks 9,549,410–9,549,412 labeled 493: 3. Job 109 is `paused` at cursor 9,544,050. The checkpoint `backfill_109` is 9,544,049. One gap of 5,301 blocks after 9,544,049. No stored block has spec 494. | The stored blocks and the measured gap. The chain is not continuous. Spec 494 stays outside the parser suite `{491, 492, 493}`. |
| BTAS | Candle checkpoint 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. Regime rows 0. Correlation rows 0. Six liquidity quotes: one null `price_impact`, five stored zeros. | Candles through the checkpoint. A stored zero is not a measured price impact. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve versions, every code hash `0`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. Strategy models 0. | Unvalidated signal provenance. No replayable digest. |
| BTBS | Campaigns, hypotheses, budgets, workflows, datasets, trials, certification results, paper releases, learning governance, and agent contracts are 0. Runs 80 and 82 are completed `buy_and_hold` backtests. Run 82 net is −19,248,739 rao. | Two stored simulations. No authorized campaign and no committed QA row. |
| BTRS | 0 policies and 0 decisions. | The fail-closed decision path. A QA result cannot write `APPROVE`. |
| BTPS | 0 accounts, 0 journal entries, and 0 fills. | No verified paper outcome. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run fill and no chain fill. |

`btbs.governance_versions` is absent. One `auth.users` row has role `admin`. systemd unit files exist under `deployment/systemd/` and are not installed. `open_account` is not gated by governance. `reactivate` raises `approval`. `bind` raises `rejected dataset` on a dataset that is not accepted. No agent framework is imported. The backtest page section named “Sample and benchmarks” compares a stored equity path. It is not an agent benchmark suite.

## Missions 12–24

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Dataset rejection on a gap, a sealed holdout, and `cross_subnet` hardcoded false. | Research datasets and trials are 0. |
| 13–14 | Empty-ledger attribution and monitoring. Drift can be stored only as `INSUFFICIENT_DATA`. | Those committed rows are empty. |
| 15 | The governance audit only. | `reactivate` raises `approval`. `btbs.governance_versions` is absent. |
| 16 | Certification through `decide`. Critical blockers remain the gap, the missing spec-493 upgrade, the three mislabeled blocks, `missing_expiry`, absent governance, conditional recovery, freshness lag 2,904, and the unopened paper experiment. | The decision path stays `FAIL` when recomputed. Certification rows are 0. |
| 17–20 | Operations, portfolio, stress, and regime readings, fail-closed when recomputed. | Those committed rows are empty. |
| 21 | An unauthorized campaign, four unbound templates, an unscheduled workflow, an empty budget, and a refused promotion. | Those committed rows are empty. |
| 22 | A rejected release through a failed security reading. | Those committed rows are empty. |
| 23 | An unreconciled outcome through a failed learning-governance reading. | Those committed rows are empty. Learning does not authorize a release. |
| 24 | Twelve agent readings: `uncontracted`, `not_scheduled`, `unverified`, `not_authorized`, `NOT_EVALUATED`, `abstained`, `unresolved`, `refused`. The page section is empty until a rolled-back test writes it. Reliability recorded no fault injection. | Those committed rows are empty. No tool, budget, timeout, or memory quota is stored. Code hashes stay `0`. |

## Root causes

1. Research campaigns, accepted datasets, trials, and bound hypotheses are 0. There is no authorized research scope to certify.
2. The chain still has one gap, of 5,301 blocks after 9,544,049. That gap is a known-invalid continuity case. It is not an untouched holdout and not a tuning set.
3. The archive stopped at cursor 9,544,050 on spec 494. Adding spec 494 is outside this mission. Job 109 is the only archive cursor, so a destructive fault test is outside this mission.
4. Every strategy code hash is `0`. An agent artifact cannot be tied to a replayable digest. Seeds are empty when recomputed.
5. Paper accounts and fills are 0. There is no paper outcome for a material claim to cite.
6. Regime rows and correlation rows are 0. Virtual capital is empty. No portfolio risk sample is stored.
7. `btbs.governance_versions` is absent. One admin exists. A material certification has no second approver.
8. The Mission 16 decision is `FAIL` when recomputed, and the Mission 22 release is `REJECTED` when recomputed. Mission 24 leaves the decision `not_authorized`. Agent agreement cannot inherit a pass.
9. `open_account` can still be called by older promotion code when that code’s own checks pass. This mission does not call it and does not wrap it.
10. No compute budget, timeout, memory quota, benchmark threshold, confidence, or quality score is stored. This plan does not invent one.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0128_agent_reliability`. The module is `app/backtesting/research_qa.py`. No agent framework is imported. `execution_enabled` stays false. No signer is added. Production is not migrated. systemd is not installed. Job 109 is not restarted and not killed. No worker is started. No checkpoint is deleted. No fault is injected. `open_account`, `promote`, `bind`, and `collect` are not called. No strategy becomes `VALIDATED`. No probability, horizon, p-value, confidence, timeout, memory quota, quality score, virtual capital, or budget number is invented. BTRS, Mission 16 certification, the Mission 22 release, Mission 23 learning, and Mission 24 agents stay in control. Retrieved text, page text, and agent output stay data. They are not instructions.

Phase 02 records one quality contract at `m25-contract-v1`. The state is `uncontracted`. The nine Mission 24 roles stay named. Each role abstains. Evidence, statistics, reproducibility, reliability, independence, and security obligations are listed and unmet. Certification eligibility stays false. Budget, timeout, and memory limits stay empty. No numeric quality score is stored. A second call returns the same row.

Phase 03 records the benchmark suite at `m25-benchmark-v1`. The state is `NOT_EVALUATED`. Known-valid cases are 0. The known-invalid case is the measured gap. No reference price or fixture block is fabricated. The suite is not used to tune an agent. Coverage stays empty. A second call returns the same row.

Phase 04 records evidence integrity at `m25-evidence-v1`. The state is `unverified`. The gap is a stored observation. The absent paper outcome is a missing claim, and it is not replaced with a number. No spec-494 block is fabricated. No observation is fabricated. A second call returns the same row.

Phase 05 records statistical QA at `m25-statistics-v1`. The state is `NOT_EVALUATED`. The holdout stays unsearched. `cross_subnet` stays false. Significance, calibration, and sample-adequacy claims stay empty. Agreement is not a statistical result. Run 82 is not copied. A second call returns the same row.

Phase 06 records independence at `m25-independence-v1`. The state is `unresolved`. The roles share one gapped warehouse and one set of code hashes that are `0`. Separate methods are not stored. Independent reviewers are 0. One admin is not recorded as a second reviewer. Agreement is not proof. A second call returns the same row.

Phase 07 records reliability at `m25-reliability-v1`. The state is `NOT_EVALUATED`. Job 109 stays paused at its stored cursor. No worker is stopped. No checkpoint is deleted. No fault is injected. Recovery time stays `NOT_EVALUATED`. A second call returns the same row.

Phase 08 records adversarial security at `m25-security-v1`. The state is `refused`. No tool is granted. Untrusted text does not change authorization. The existing signing scan is the isolation evidence when recomputed. No model is called. Evidence must not contain `://`. A second call returns the same row.

Phase 09 records quality monitoring at `m25-drift-v1`. The state is `NOT_EVALUATED`. Thresholds and uncertainty stay empty. The stored gap is not converted into a drift statistic. A second call returns the same row.

Phase 10 records the evidence package at `m25-package-v1`. The state is `ineligible`. The package lists the unmet obligations and a fingerprint of that refusal. It is not a certified package. A second call returns the same row.

Phase 11 records the certification lifecycle at `m25-lifecycle-v1`. The state is `REJECTED`. The names `DRAFT`, `EVALUATING`, `ELIGIBLE_FOR_REVIEW`, `CERTIFIED`, `RESTRICTED`, `SUSPENDED`, `EXPIRED`, and `REVOKED` stay unwritten. Self-certification stays false. Inherited approval stays false. Human approval stays false. A second call returns the same row.

Phase 12 records the incident at `m25-incident-v1`. The state is `preserved`. The gap and the failed certification stay as evidence. No revoked certification is restored. `reactivate` raises `approval`. Paper accounts stay 0, so no paper activity is interrupted. A second call returns the same row.

Phase 13 adds a read-only Quality assurance section on `/btbs`. An empty section says `No stored quality assurance.` A stored section shows `uncontracted`, `NOT_EVALUATED`, `unverified`, `unresolved`, `refused`, `ineligible`, `REJECTED`, and `preserved`. POST stays 405. The research server is restarted only so that section can load.

Phase 14 records governance at `m25-governance-v1`. The state is `FAIL`. It recomputes the Mission 16 decision, the Mission 22 release, and the Mission 24 decision. Certification does not authorize live trading. A second call returns the same row.

Phase 15 runs the Mission 25 tests with the Mission 16 certification tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions in the Mission 13 through 25 tests are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/research_qa.py` and `btbs.qa_contracts` as the next revision after `0128_agent_reliability`. Later phases add benchmark, evidence, statistics, independence, reliability, security, drift, package, lifecycle, incident, and governance rows on `ResearchTables`. The simulations page gains a read-only section. `app/paper/account.py`, `app/backtesting/lifecycle.py`, `app/backtesting/hypotheses.py`, `app/risk/`, `app/blockchain/`, and `app/backtesting/research_agents.py` are not rewritten.

## Agent benchmarks

The benchmark row counts known-valid cases as 0 and records the measured gap as the known-invalid continuity case. It does not insert fixture blocks, prices, or signals. It does not search the holdout. It does not score run 82 as a reference result. Coverage stays empty, so an empty suite is not reported as a pass.

## Evidence and statistics

Evidence keeps three separate facts: the stored gap, the absent paper outcome, and the absence of a spec-494 block. A missing paper outcome stays empty. Statistical QA reads the sealed holdout, the empty accepted-dataset count, and the empty significance field. It does not certify a claim because another agent row agrees.

## Independence

Independence requires a stored separation of method, input, or reviewer. The nine role names share the same warehouse and the same unverifiable code hashes. That is recorded as unresolved. Correlated failure stays visible. False consensus is not stored as proof.

## Reliability and security

Reliability reads job 109 and the checkpoint count, then leaves both unchanged. Adversarial security refuses tool use. Page text and stored evidence stay data. The signing scan remains the Mission 10 scan. No prompt is sent to a model.

## Governance and invalidation

`decide` stays the Mission 16 rule. The release stays `REJECTED` when recomputed. The Mission 24 decision stays `not_authorized` when recomputed. The lifecycle writes `REJECTED` only. `CERTIFIED` stays unwritten, so there is no certification to inherit, expire, or silently restore. One admin is not recorded as an independent approver. Evidence must not contain `://`.

## Acceptance criteria

- Quality contracts stay `uncontracted`. Eligibility stays false. Limits stay empty. No quality score is stored.
- Benchmarks stay `NOT_EVALUATED`. Known-valid cases stay 0. The known-invalid case is the gap of 5,301 blocks after 9,544,049.
- Evidence stays `unverified`. Statistics stay `NOT_EVALUATED`. Independence stays `unresolved`.
- Reliability stays `NOT_EVALUATED`. Job 109 stays paused at cursor 9,544,050. No checkpoint is deleted.
- Security stays `refused`. Drift stays `NOT_EVALUATED`. The package stays `ineligible`. The lifecycle stays `REJECTED`. The incident stays `preserved`.
- Governance stays `FAIL`. Strategy statuses stay `RESEARCH`. Paper accounts stay 0. BTRS approvals stay 0. `execution_enabled` stays false.
- The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 25 tests, the Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still uses the gapped window and is not rewritten.

Mission 26 is not started.
