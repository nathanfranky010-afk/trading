Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 24 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0116_learning_governance`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

There is no agent module and no agent framework in `app/`. A research task, an agent contract, a validation opinion, an adversarial finding, and a governed recommendation are absent. Empty measurements stay empty. Consensus is not stored, because no agent result exists.

## Inventory

| System | Stored state | What an agent can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,787, 493 = 9,064. One upgrade row, 491 to 492. No upgrade row reaches spec 493. Blocks 9,549,410–9,549,412 labeled 493: 3. Job 109 is `paused` at cursor 9,544,050. The checkpoint `backfill_109` is 9,544,049. One gap of 5,301 blocks after 9,544,049. The archive process stopped on spec 494. No stored block has spec 494. | The stored blocks. The chain is not continuous. Spec 494 is outside the parser suite `{491, 492, 493}`. |
| BTAS | Candle, flow, trade, and liquidity checkpoints are 9,555,569, which is 2,904 blocks behind `live_blocks` at 9,558,473. Regime rows 0. Correlation rows 0. Six liquidity quotes: one null `price_impact`, five stored zeros. | Candles through the checkpoint. A stored zero is not a measured price impact. No regime feature is stored. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve versions, every code hash `0`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. Strategy models 0. | Unvalidated signal provenance. No model registry row and no replayable digest. |
| BTBS | Research campaigns, hypothesis registries, hypotheses, budgets, workflows, experiments, trials, datasets, learning rows, paper releases, and certification results are 0. Runs 80 and 82 remain completed `buy_and_hold` backtests. Run 82 net is −19,248,739 rao. | Two stored simulations. No authorized campaign and no committed agent row. |
| BTRS | 0 policies and 0 decisions. `r` and `d` are unset. `risk_free_per_period` is null. | The fail-closed decision path. An agent recommendation cannot write `APPROVE`. |
| BTPS | 0 accounts, 0 journal entries, and 0 fills. | No verified paper outcome. |
| BTES | 0 orders. Live execution is not implemented. | No dry-run fill and no chain fill. |

`btbs.governance_versions` is absent. One `auth.users` row has role `admin`. Recomputing the Mission 16 decision stays `FAIL`. Recomputing the Mission 22 release stays `REJECTED`. Recomputing Mission 23 learning stays unauthorized, and its governance reading stays `FAIL`. systemd unit files exist under `deployment/systemd/` and are not installed. `open_account` is not gated by governance. `reactivate` raises `approval`. `bind` raises `rejected dataset` on a dataset that is not accepted.

The existing workers are the archive reader, the research page server, and the paper worker. The paper worker does not take an advisory lock. The archive reader is stopped. None of these workers is a research agent.

## Missions 12–23

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12 | Dataset rejection on a gap, a sealed holdout, and `cross_subnet` hardcoded false. | Research datasets and trials are 0. |
| 13–14 | Empty-ledger attribution and monitoring. Drift can be stored only as `INSUFFICIENT_DATA`. | Those committed rows are empty. |
| 15 | The governance audit only. | `reactivate` raises `approval`. |
| 16 | Certification through `decide`. | The decision is `FAIL`. Certification rows are 0. |
| 17–20 | Operations, portfolio, stress, and regime readings, fail-closed when recomputed. | Those committed rows are empty. |
| 21 | An unauthorized campaign, four unbound templates, an unscheduled workflow, an empty budget, and a refused promotion. | Those committed rows are empty. `scheduled_jobs` stays 0 when recomputed. |
| 22 | A rejected release through a failed security reading. | Those committed rows are empty. |
| 23 | An unreconciled outcome through a failed learning-governance reading. The page section is empty until a rolled-back test writes it. | Those committed rows are empty. |

## Root causes

1. Research campaigns, workflows, budgets, and bound hypotheses are 0. There is no authorized scope to assign to an agent.
2. The chain still has one gap, of 5,301 blocks after 9,544,049. An accepted dataset does not exist. The holdout is not searched.
3. The archive stopped at cursor 9,544,050 on spec 494. The supported parser suite remains `{491, 492, 493}`. Adding spec 494 is outside this mission.
4. Every strategy code hash is `0`. An agent artifact cannot be tied to a replayable digest.
5. Paper accounts and fills are 0. Learning outcomes are unreconciled when recomputed. There is no paper result for an agent to validate.
6. Regime rows and correlation rows are 0. Portfolio and risk agents have no stored covariance sample. Virtual capital is empty. `r` and `d` are unset.
7. `btbs.governance_versions` is absent. One admin exists. A material recommendation has no second approver.
8. The Mission 16 decision is `FAIL`, and the Mission 22 release is `REJECTED`. An agent recommendation cannot inherit a pass or an active release.
9. `open_account` can still be called by older promotion code when that code’s own checks pass. This mission does not call it and does not wrap it.
10. No compute budget, timeout, memory quota, or concurrency limit is stored. This plan does not invent one.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0116_learning_governance`. The module is `app/backtesting/research_agents.py`. No agent framework is imported. `execution_enabled` stays false. No signer is added. Production is not migrated. systemd is not installed. Job 109 is not restarted and not killed. No worker is started. `open_account`, `promote`, `bind`, and `collect` are not called. No strategy becomes `VALIDATED`. No probability, horizon, p-value, confidence, timeout, memory quota, concurrency limit, virtual capital, or budget number is invented. BTRS, certification, the Mission 22 release, and Mission 23 learning stay in control. Retrieved text and agent output stay data. They are not instructions.

Phase 02 records one contract reading at `m24-contract-v1`. The state is `uncontracted`. The named roles are `coordinator`, `provenance`, `research`, `validation`, `adversarial`, `portfolio`, `risk`, `aggregation`, and `decision`. Each role abstains. Authority stays empty. No tool is granted. A second call returns the same row.

Phase 03 records coordination at `m24-coordinator-v1`. The state is `not_scheduled`. Tasks are 0. The dependency graph is empty. Scheduled jobs stay 0. Job 109’s cursor and status stay unchanged. The coordinator does not escalate a privilege. A second call returns the same row.

Phase 04 records provenance at `m24-provenance-v1`. The state is `unverified`. The stored gap is the measured gap of 5,301 blocks after 9,544,049. No stored block is spec 494. Event, observation, and availability times for a paper fill stay empty. No observation is fabricated. A second call returns the same row.

Phase 05 records the research agent at `m24-research-v1`. The state is `not_authorized`. Campaigns are 0. The four templates stay unbound. The agent does not authorize its own campaign. A second call returns the same row.

Phase 06 records independent validation at `m24-validation-v1`. The state is `NOT_EVALUATED`. The holdout stays unsearched. `cross_subnet` stays false. Significance stays empty. The validation row does not copy a research-agent conclusion. A second call returns the same row.

Phase 07 records the adversarial review at `m24-adversarial-v1`. The state is `abstained`. The preserved finding is the stored gap, the absent paper outcome, and the rejected release. No contradictory finding is deleted. A second call returns the same row.

Phase 08 records portfolio and risk review at `m24-risk-v1`. The state is `NOT_EVALUATED`. Correlation rows are 0. Virtual capital stays empty. BTRS decisions stay 0. The review does not write `APPROVE`. A second call returns the same row.

Phase 09 records aggregation at `m24-aggregation-v1`. The state is `unresolved`. Missing evidence stays listed. Confidence stays empty. Agreement among absent results is not stored as proof. A second call returns the same row.

Phase 10 records decision intelligence at `m24-decision-v1`. The state is `not_authorized`. A recommendation is not an authorization. No release, promotion, or paper account is granted. `reactivate` raises `approval`. A second call returns the same row.

Phase 11 records permissions at `m24-permission-v1`. The state is `refused`. The default is read-only. No tool, budget, timeout, or memory quota is granted. Those limits stay empty. A second call returns the same row.

Phase 12 records reproducibility at `m24-reproduction-v1`. The state is `NOT_EVALUATED`. Code hashes stay `0`, so an agent version is unverifiable. Seeds stay empty. A second call returns the same row.

Phase 13 adds a read-only Agents section on `/btbs`. An empty section says `No stored research agent.` A stored section shows `uncontracted`, `not_scheduled`, `unverified`, `not_authorized`, `NOT_EVALUATED`, `abstained`, `unresolved`, and `refused`. POST stays 405. The research server is restarted only so that section can load.

Phase 14 records reliability at `m24-reliability-v1`. The state is `NOT_EVALUATED`. No worker is stopped. No checkpoint is deleted. No fault is injected. Job 109 stays paused at its stored cursor. A second call returns the same row.

Phase 15 runs the Mission 24 tests with the Mission 16 certification tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions in the Mission 13 through 24 tests are repinned to the final head. The gapped window is not accepted. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/research_agents.py` and `btbs.agent_contracts` as the next revision after `0116_learning_governance`. Later phases add coordinator, provenance, research, validation, adversarial, risk, aggregation, decision, permission, reproduction, and reliability rows on `ResearchTables`. The simulations page gains a read-only section. `app/paper/account.py`, `app/backtesting/lifecycle.py`, `app/backtesting/hypotheses.py`, `app/risk/`, and `app/blockchain/` are not rewritten.

## Agent contracts and permissions

Each role has a name, a rule version, an abstention, and an empty authority. The research role cannot call `bind` or insert a campaign. The validation role is a separate row from the research role. The risk role cannot insert a BTRS decision. The decision role cannot set `execution_enabled` true and cannot open an account. The coordinator cannot change job 109. No role receives a tool list. Prompt text, page text, and stored evidence stay data.

## Independent validation

Validation runs only after the research row is `not_authorized`. It reads the sealed holdout, the empty accepted-dataset count, and the empty significance field. It does not search the holdout and does not copy run 82 into a validation result. A missing sample stays `NOT_EVALUATED`.

## Evidence conflicts

Aggregation keeps the provenance gap, the unreconciled paper outcome, the rejected release, and the failed certification decision as separate inputs. It does not collapse them into one passing conclusion. Confidence stays empty. An unresolved critical conflict stays `unresolved`.

## Governance and security

`decide` stays the Mission 16 rule. The release stays `REJECTED` when recomputed. Learning governance stays `FAIL` when recomputed. `reactivate` stays refused. One admin is not recorded as a second approver. Evidence must not contain `://`. The signing scan remains the existing isolation scan.

## Reliability

No agent worker is added. Job 109 is read and left `paused` at cursor 9,544,050. No checkpoint is deleted. No fault is injected. A repeated call returns the stored row for that rule version. The research server is restarted only for the Phase 13 page section.

## Acceptance criteria for the proposed phases

- Contracts stay `uncontracted`. Coordination stays `not_scheduled`. Scheduled jobs stay 0.
- Provenance stays `unverified` while the gap of 5,301 blocks after 9,544,049 remains. No spec-494 block is fabricated.
- The research agent stays `not_authorized`. The four templates stay unbound.
- Validation and risk review stay `NOT_EVALUATED`. The adversarial review stays `abstained`.
- Aggregation stays `unresolved`. The decision stays `not_authorized`. Permissions stay `refused`.
- Reproduction stays `NOT_EVALUATED` while every code hash is `0`.
- Strategy statuses stay `RESEARCH`. Paper accounts stay 0. BTRS approvals stay 0. `execution_enabled` stays false.
- The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405. Job 109 stays paused at cursor 9,544,050.

## Testing plan

Each phase has one rolled-back test on `btis_test`. Phase 15 runs the Mission 24 tests, the Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out while job 109 holds the archive cursor. `tests/test_mission13_page.py` still uses the gapped window and is not rewritten.

Mission 25 is not started.
