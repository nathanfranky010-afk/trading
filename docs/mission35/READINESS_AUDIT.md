# Mission 35 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0254_adaptive_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No hypothesis was generated. No experiment was started. No strategy was promoted. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused.

Missions 31 through 34 did not certify data, an execution model, a portfolio, or a monitor. Twelve `RESEARCH` strategies with code hash `0` are not a revision lineage. An empty journal is not paper feedback. A research agent with no stored contract has no tool and cannot certify itself.

## Inventory

| System | Stored state | What a later lifecycle phase can use |
| --- | --- | --- |
| BTSS | 12 strategies, all `RESEARCH`. 12 versions, every `code_hash` is `0`. 1,536 signals, all `UNVALIDATED`. | No validated strategy and no verifiable source hash. |
| BTBS research | Datasets 0. Hypotheses 0. Approvals 0. Campaigns 0. Paper experiments 0. Validation folds 0. Portfolio books 0. | The hypothesis and experiment functions. They have no accepted dataset and no book. |
| BTBS governance | `btbs.governance_versions` is absent. Paper releases 0. Agent contracts 0. Learning outcomes 0. | Fail-closed recorders. Their committed rows are 0. |
| Missions 31–34 | Data, simulation, construction, and adaptive certifications are 0. Adaptive assurance rows are 0. | No certified input for a new hypothesis. |
| BTAS execution | Liquidity estimates 6: five impacts are 0 and one is NULL. Quarantined issues 2,459. | The failed cost reading. A zero impact is not a robustness result. |
| BTRS / BTPS | Risk policies 0. Risk decisions 0. Paper accounts 0. Paper entries 0. | No budget and no virtual ledger. |
| BTIS | One gap of 5,301 blocks after 9,544,049. Job 109 is paused at cursor 9,544,050. | The paused job. No research job was started. |

## Verified prior missions

The recorders exist. Their committed research rows are 0 unless the inventory says otherwise. This audit did not recompute them.

| Mission | Verified in code | Lifecycle meaning |
| --- | --- | --- |
| 12–13 | `promotion.review` and `promote` open a paper account only from an approved review. `experiment.open_experiment` calls `promote` and requires a portfolio and a rebalance with zero trades. | No approval and no book exist. `promote` was not called. |
| 14 | `lifecycle.reactivate` raises `ConfigError` containing `approval`. Suspension requires an accepted dataset. | Reactivation is refused. No lifecycle event is stored. |
| 15–21 | Champion comparison, promotion requests, and orchestration stay fail-closed. A campaign is `not_authorized`. A hypothesis registry is `not_registered`. An experiment is `not_run`. Promotion is `refused`. | No campaign, budget, or scheduled job is stored. |
| 22 | `paper_release.record_release` stores `REJECTED` when every code hash is `0`, campaigns are 0, and `governance_versions` is absent. Virtual capital stays empty. | A rejected release is not paper approval. |
| 23 | Learning lifecycle is `not_recommended`. Governance is `FAIL`. `cross_subnet` stays false. | Feedback does not recommend a revision. |
| 24 | Agent contract is `uncontracted`. Research is `not_authorized`. Permission is `refused`, read-only, with no tool and empty budget, timeout, and memory quota. | An agent cannot certify or activate its own work. |
| 25–30 | Quality assurance, telemetry, recovery, security, performance, and release stay fail-closed. | None of them grants a lifecycle transition. |
| 31–34 | Data, execution, portfolio, and monitoring assurance stay `not_authorized`. Certified stays false. | There is no certified evidence to turn into a hypothesis. |

`app/backtesting/lifecycle.py`, `promotion.py`, `experiment.py`, `paper_release.py`, `research_orchestration.py`, `research_agents.py`, `learning.py`, and `allocation_monitoring.py` stay as they are. Mission 35 must not overwrite them.

## What the current lifecycle actually does

`promote` opens one paper account from an approval whose state is `approved` and whose `execution_enabled` is false. It uses the comparison's stored capital. There is no approval, so this path cannot run. This audit did not call it. `open_account` itself remains ungated, and this mission must not call it either.

`open_experiment` refuses a missing rebalance or a rebalance whose trade count is not zero, then calls `promote`. Paper experiments are 0.

`reactivate` deletes its arguments and raises. It does not move a strategy to an active state.

`record_campaign` stores `not_authorized` when governance is absent and job 109 is paused. It does not start a job. The twelve named steps are a label, not a running workflow. `record_hypotheses` stores `not_registered`. `record_experiment` stores `not_run`. `record_promotion` stores `refused`.

`record_release` stores `REJECTED`. The fingerprint hashes that rejected payload. It does not package a release or set virtual capital.

`record_permission` stores `refused` only after the agent decision is `not_authorized` and no tool was granted. Agent contracts are 0, so that refusal is not committed.

The page already has Research, Research orchestration, Release, Agents, Learning, and a Monitor line whose empty text is `No stored lifecycle.` Allocation monitoring is the last research section.

## Missing lifecycle capabilities

1. No lifecycle contract binds a strategy identity, a parent version, an expiry, or a fingerprint. `governance_versions` is absent.
2. No hypothesis is stored. Datasets, falsification criteria, and certified inputs are 0.
3. No experiment is registered. Campaigns, paper experiments, seeds, and resource budgets are 0. Job 109 stays paused.
4. Strategy versions are 12 and every `code_hash` is `0`. There is no parent-child lineage and no verifiable source.
5. Validation folds are 0. The holdout was not searched. `cross_subnet` stays false. No multiple-testing correction is stored.
6. Execution revalidation has the same six quotes: five zero impacts, one null impact, and 2,203 quarantined fee identities. No execution certificate exists.
7. Portfolio impact has no book, no correlation row, and no risk policy.
8. No independent reviewer is stored. Agent permission is not a reviewer signature.
9. Paper promotion is not approved. Approvals are 0. Paper accounts are 0. The paper release path stays `REJECTED` when recomputed.
10. Paper observation has no journal. Monitoring assurance is not stored. No feedback hypothesis was generated.
11. No suspension, retirement, or reinstatement event is stored. `reactivate` remains refused.
12. `/btbs` has no research-lifecycle section. The page ends at Allocation monitoring.

## Root causes

1. Dataset acceptance never ran, so review, promotion, experiment opening, and lifecycle suspension have no input.
2. Strategy publication stored `code_hash` `0`. A revision cannot fingerprint a source that was not stored.
3. Governance versions were never created. Paper release and campaigns refuse to proceed while that relation is absent, and this mission does not create it.
4. Agents were left uncontracted and without a tool. Self-certification is already refused.
5. Missions 31 through 34 left their certificates unauthorized. A hypothesis cannot cite certified evidence that is not stored.
6. The paper journal and the risk tables were left empty. Promotion would create an account, which is not approved.
7. Job 109 is paused. An experiment scheduler must not resume it.

## Proposed architecture

New module `app/backtesting/research_lifecycle.py`. It records measurements. It does not call `promote`, `open_account`, `open_experiment`, `reactivate`, `record_campaign`, `record_release`, or `record_contract`. It does not generate a hypothesis, start a job, write a code hash, or change a strategy status.

Chain:

`record_cycle_contract` → `record_cycle_hypothesis` → `record_cycle_experiment` → `record_cycle_revision` → `record_cycle_statistics` → `record_cycle_execution` → `record_cycle_portfolio` → `record_cycle_review` → `record_cycle_promotion` → `record_cycle_observation` → `record_cycle_retirement` → `record_cycle_certificate` → page → `record_cycle_stress` → `record_cycle_assurance`

Every row uses `execution_enabled` false and `result_is_performance` false. Evidence must not contain `://` or `CERTIFIED`. A blank operator raises `ConfigError`. A paper account or a `VALIDATED` strategy raises `ConfigError` containing `cycle`. Duplicate `rule_version` returns the stored row. New tables use `ResearchTables`. NULL stays NULL.

The spec progression `IDEA`, `HYPOTHESIS`, `EXPERIMENTING`, `VALIDATING`, `INDEPENDENT_REVIEW`, `PAPER_APPROVED`, `PAPER_ACTIVE`, and `MONITORING` is not stored. `REJECTED` and `INSUFFICIENT_EVIDENCE` are stored as fail-closed readings, not as approvals.

| Phase | Version | State | Table | Revision |
| --- | --- | --- | --- | --- |
| 02 | `m35-contract-v1` | `uncontracted` | `btbs.research_cycle_contracts` | `0255_research_cycle_contracts` |
| 03 | `m35-hypothesis-v1` | `INSUFFICIENT_EVIDENCE` | `btbs.research_cycle_hypotheses` | `0256_research_cycle_hypotheses` |
| 04 | `m35-experiment-v1` | `not_run` | `btbs.research_cycle_experiments` | `0257_research_cycle_experiments` |
| 05 | `m35-revision-v1` | `NOT_EVALUATED` | `btbs.research_cycle_revisions` | `0258_research_cycle_revisions` |
| 06 | `m35-statistics-v1` | `NOT_EVALUATED` | `btbs.research_cycle_statistics` | `0259_research_cycle_statistics` |
| 07 | `m35-execution-v1` | `FAIL` | `btbs.research_cycle_execution` | `0260_research_cycle_execution` |
| 08 | `m35-portfolio-v1` | `not_authorized` | `btbs.research_cycle_portfolio` | `0261_research_cycle_portfolio` |
| 09 | `m35-review-v1` | `not_authorized` | `btbs.research_cycle_reviews` | `0262_research_cycle_reviews` |
| 10 | `m35-promotion-v1` | `REJECTED` | `btbs.research_cycle_promotions` | `0263_research_cycle_promotions` |
| 11 | `m35-observation-v1` | `NOT_EVALUATED` | `btbs.research_cycle_observations` | `0264_research_cycle_observations` |
| 12 | `m35-retirement-v1` | `not_authorized` | `btbs.research_cycle_retirements` | `0265_research_cycle_retirements` |
| 12b | `m35-certification-v1` | `not_authorized` | `btbs.research_cycle_certifications` | `0266_cycle_certification` |
| 13 | page | read-only | none | none |
| 14 | `m35-stress-v1` | `not_run` | `btbs.research_cycle_stress` | `0267_research_cycle_stress` |
| 15 | `m35-assurance-v1` | `not_authorized` | `btbs.research_cycle_assurance` | `0268_research_cycle_assurance` |

`0268_research_cycle_assurance` revises `0267_research_cycle_stress`. The certification revision is `0266_cycle_certification` because `0266_research_cycle_certifications` does not fit the 32-character alembic version column. Each upgrade grants writer DML, reader SELECT, and writer sequence use. Downgrade refuses when rows exist.

Phase 02 stores scope `research database`. Strategy identity, fingerprint, and expiry stay empty.

Phase 03 stores datasets 0, hypotheses 0, data certifications 0, and adaptive certifications 0. Falsification criteria stay NULL. State stays `INSUFFICIENT_EVIDENCE`. No hypothesis text is invented.

Phase 04 stores campaigns 0, paper experiments 0, and seed NULL. State stays `not_run`. Job 109 is not resumed.

Phase 05 stores version rows 12 and nonzero code hashes 0. Parent lineage stays NULL. State stays `NOT_EVALUATED`. No version row is rewritten.

Phase 06 stores validation folds 0, `holdout_searched` false, and `cross_subnet` false. State stays `NOT_EVALUATED`. The 289-bucket phrase is not weakened.

Phase 07 stores quote rows 6, zero impacts 5, null impacts 1, and fee-identity issues 2,203. State stays `FAIL` while nonzero impacts are 0. `sim_swap` is not called.

Phase 08 stores portfolio books 0, correlation rows 0, and risk policies 0. State stays `not_authorized`. `evaluate` is not called.

Phase 09 stores reviewer count 0 and `self_certified` false. State stays `not_authorized`. No agent contract is inserted.

Phase 10 stores approvals 0, paper accounts 0, and `governance_present` false. State stays `REJECTED`. `promote` and `open_account` are not called.

Phase 11 stores paper entries 0 and confirmed cause NULL. State stays `NOT_EVALUATED`. No new hypothesis is written.

Phase 12 stores `retired` false and `reinstated` false. State stays `not_authorized`. `reactivate` is not called. Strategies stay `RESEARCH`.

Phase 13 adds a read-only Research lifecycle section on `/btbs` after Allocation monitoring. Empty text is `No stored research lifecycle.` The reader stops before stress and assurance. The section shows `uncontracted`, `INSUFFICIENT_EVIDENCE`, `not_run`, `NOT_EVALUATED`, `FAIL`, `not_authorized`, and `REJECTED`. It does not show `PAPER_ACTIVE`, `PAPER_APPROVED`, `VALIDATING`, `CERTIFIED`, or `m35-assurance`. The existing texts `No stored lifecycle.`, `No stored research campaign.`, and `No stored paper release.` stay. POST `/btbs` stays 405. The research server is restarted only so the new section can load.

The page includes the experiment state `not_run` because that phase is before certification. Stress is a second `not_run` and stays off the page. The page test runs before the stress migration exists, so `m35-assurance` is absent.

Phase 14 calls `signing_offenders()` and stores `not_run`. No strategy status changes and no tool is granted. A clear scan is not an agent safety test.

Phase 15 stores `not_authorized` through `record_cycle_assurance`. Certified stays false. `authorizes_live` stays false. `activates_strategy` stays false. Scope is `research database`. Evidence says this reading does not certify a lifecycle and does not authorize live trading.

## Agent permissions

The review reading records that no agent contract is stored and `self_certified` is false. It does not grant a tool, a budget, a timeout, or a memory quota. An agent cannot approve the certificate. The stress phase does not insert a permission row.

## Experiments and statistics

The experiment reading counts campaigns and paper experiments. Both are 0. Seed stays NULL. Statistics count validation folds. The count is 0. Holdout search and `cross_subnet` stay false. No p-value and no multiple-testing correction are stored.

## Execution, portfolio, BTRS, and BTPS

Execution repeats the failed quote counts and does not price a swap. Portfolio counts books, correlations, and policies. Promotion counts approvals and paper accounts and stays `REJECTED`. Observation counts the empty journal. No account is opened and no fill is posted.

## Approval, suspension, and recertification

Promotion does not create an approval. Retirement does not suspend or retire a strategy. Reinstatement stays false because `reactivate` is not called and no human approval is stored. Certification stays `not_authorized` with reviewer count 0 and expiry empty. Assurance does not activate a strategy.

## Independent certification

Certification requires hypothesis `INSUFFICIENT_EVIDENCE`, execution `FAIL`, and promotion `REJECTED`, then stores `not_authorized`. Evidence must not contain `CERTIFIED`. Stress is `not_run`. Assurance does not authorize live trading.

## Affected files

- `app/backtesting/research_lifecycle.py`
- `app/database/models/btbs.py`, appended after `AdaptiveAssurance`
- `migrations/versions/0255_research_cycle_contracts.py` through `0268_research_cycle_assurance.py`
- `app/api/btbs_read.py` and `app/api/btbs_page.py`
- `tests/test_mission35_*.py`
- `docs/mission35/` and `docs/PROGRESS.md`
- Alembic equality pins for Missions 13–35, excluding tests that still expect `0005_btbs_schema`

Not changed: `lifecycle.py`, `promotion.py`, `experiment.py`, `paper_release.py`, `research_orchestration.py`, `research_agents.py`, `learning.py`, `allocation_monitoring.py`, paper, risk, collectors, and deployment units.

## Acceptance criteria

- Head on `btis_test` is `0268_research_cycle_assurance` after the last test upgrades.
- The new research-cycle tables are 0 after rollback.
- Datasets, hypotheses, approvals, campaigns, paper experiments, paper accounts, and `VALIDATED` strategies stay 0.
- Strategy versions stay 12, every `code_hash` stays `0`, and strategies stay `RESEARCH`.
- Signals stay 1,536 `UNVALIDATED`.
- Liquidity estimates stay 6. Their impacts stay five zeros and one NULL.
- Quarantined issues stay 2,459. Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049. `governance_versions` stays absent.
- `execution_enabled` stays false on every new row. Evidence contains neither `://` nor `CERTIFIED`.
- The page section is `Research lifecycle`. Empty text is `No stored research lifecycle.` `No stored lifecycle.` remains. POST `/btbs` stays 405.
- Acceptance runs the Mission 35 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, then rolls back.
- `tests/test_mission13_page.py` and the schema tests that expect `0005_btbs_schema` stay unchanged. `tests/test_service_recovery.py` is not run.
- No `promote`, no `open_account`, no `open_experiment`, no `reactivate`, and no broadcast.

## Open questions

1. `open_account` remains ungated. This mission does not wrap it and does not call it.
2. Code hash `0` stays unverifiable. No source bytes are hashed.
3. `governance_versions` stays absent. Creating that relation would change the paper-release gate, which is not approved.
4. The campaign step list is not executed. Job 109 stays paused.
5. Mission 36 is not started.
