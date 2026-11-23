# Mission 15 Phase 01 audit

Read on 2026-11-22 from `btis_test`, revision `0036_monitoring_lifecycles`. No implementation file was changed. `execution_enabled` stays false. The chain was not called. Production was not migrated.

## Inventory

| System | Stored state | What governance can use |
| --- | --- | --- |
| BTIS | 9,123 contiguous blocks, 9,549,351–9,558,473. Gap 0. `live_blocks` is 9,558,473. | The stored head. |
| BTAS | Analytics checkpoints are 9,555,569, which is 2,904 blocks behind the stored head. Regimes 0. Six runtime quotes. | The checkpoint and the quotes. No regime row. |
| BTSS | Twelve strategies, all `RESEARCH`. Twelve `strategy_versions` rows, each version `0`, each `code_hash` `0`, each `config_hash` a JSON prefix, and zero parameter rows. The registry accepts `DRAFT`, `RESEARCH`, and `DISABLED`, and refuses `VALIDATED`. The database check still lists `VALIDATED`. 1,536 signals, all `UNVALIDATED`, none with execution enabled. | The twelve research rows. The stored code hash is not a digest. |
| BTBS | Runs 80 and 82 are completed `buy_and_hold` windows. Run 82 net P&L is −19,248,739 rao. Folds 0. Research datasets, hypotheses, approvals, candidates, portfolios, experiments, attributions, and the Mission 14 monitor tables are empty after rollback. | The two runs. No frozen out-of-sample P&L and no stored approval. |
| BTRS | 0 policies and 0 decisions. A buy with a null expiry is `missing_expiry`. A buy that reaches the budget line is `risk_budget_not_configured`. | The fail-closed path. `r` and `d` are unset. |
| BTPS | 0 accounts and 0 entries. `open_account` posts a simulated deposit and does not read an approval. `promote` calls it only after `state == approved`. | No paper account. The accounting opener is ungated. |
| BTES | 0 orders. Live execution is not implemented. | Nothing to certify. |

Missions 12, 13, and 14 are implemented. Their rows were rolled back. `review` stores eight checks and refuses a blocked hypothesis and a blank operator. `cross_subnet` is hardcoded false, so a current review cannot reach `approved`. `promote` then raises `approval`. `reactivate` raises `approval`. `open_position` writes no account.

Auth has roles `viewer` and `admin`. One admin account is stored. Sign-in is on for the research server. `create_app(..., auth=None)` sets the principal `local` with role `admin`, and the test client uses that. Research pages do not write a strategy, an approval, or an account. POST `/btbs` is 405.

## Root causes

1. The published strategy version stores `code_hash` `0` and a JSON prefix in `config_hash`. A later edit of the same version string would not be detectable from that row.
2. No research dataset is stored, so there is no checksum, block window, or hypothesis snapshot to reproduce.
3. No fold stores `test_pnl_tao_rao`. The fee rate, the approving risk decision, and a stable fold pair are absent. `cross_subnet` stays false.
4. Eligibility and approval are one `research_approvals` row. A passing check list would set `approved` and `promote` would open an account. There is no pending request, no expiry, no revocation, and no second approver.
5. Mission 14 lifecycle states are `CANDIDATE`, `PAPER_ACTIVE`, `WATCH`, `REDUCED`, `SUSPENDED`, and `RETIRED`. `PAPER_ACTIVE` is never written. Those states are monitoring events. They are not an approval to trade.
6. `open_account` does not read `research_approvals`. Accounting tests call it directly. A worker that called it would bypass `promote`.
7. The registry refuses `VALIDATED`, and the database check still allows it. Nothing is `VALIDATED` today.

## Proposed architecture

Stay on `btis_test`. New tables use `ResearchTables`, so revision `0005` does not create them. `execution_enabled` stays false. `btss.strategies.status` stays `RESEARCH`. Run 82 is not copied. No approver name is invented. The one stored admin is not written down as an approver.

Phase 02 records one immutable governance version for each stored `strategy_versions` row. It copies the stored version, the stored code hash, and the stored config text. It also stores a sha256 of the strategy module that defines that name, taken at record time. Because the stored code hash is `0`, the status is `unverifiable`. A second call returns the same rows. A changed source hash is a new row. The old row is not updated. `VALIDATED` is not assigned.

Phase 03 records reproducibility for an accepted dataset. The dataset checksum, block window, source timestamps, hypothesis config hash, strategy version, and execution model are copied. A missing fee rate stays empty. No random seed is invented. The status is `not_reproduced` because no second run is compared. A checksum match is not called a statistical rerun.

Phase 04 runs the existing eight `review` checks. A blocked hypothesis writes no approval. A ready hypothesis fails out-of-sample P&L, the fee rate, BTRS, parameter stability, and cross-subnet. The evidence status is `blocked`.

Phase 05 writes an eligibility decision that is separate from approval. With blocked evidence the decision is `ineligible`. The decision id is the hash of the dataset checksum, the hypothesis name, the governance version, and the policy version `m15-eligibility-v1`. It does not call `promote` and does not set `approved`.

Phase 06 writes an approval request that stays `pending`. The operator name must be non-blank. The requester and the approver must be different principals. No second principal is stored, so the request is not approved. A blank operator is refused. Revoking a pending request returns that pending row. No paper account is opened.

Phase 07 writes governance transitions beside the Mission 14 lifecycle. The first state is `RESEARCH`, copied from `btss.strategies`. `RESEARCH_VALIDATED`, `PAPER_APPROVED`, and `PAPER_ACTIVE` are allowed by the check and are not written. A transition into `PAPER_ACTIVE` without an approved, unexpired, unrevoked request raises `approval`. `reactivate` keeps raising `approval`. `open_account` stays the accounting opener. The governance activation path is the only new entry, and it refuses.

Phase 08 writes one invalidation per unverifiable version. The reason is that the stored code hash is not a digest. A second call returns the row. Recovery does not clear it. No approval is restored.

Phase 09 adds a read-only Governance section on `/btbs`. An empty section says `No stored governance.` A stored section shows `unverifiable`, `not_reproduced`, `blocked`, `ineligible`, `pending`, and `RESEARCH`. A missing fee and a missing P&L stay withheld. POST stays 405. The page does not show an approval or a validation that is not stored.

Phase 10 runs the Mission 15 tests with the Mission 12 promotion test, the Mission 13 and 14 acceptance files, and the isolation scan. Version assertions move to the new head. Schema tests that expect revision `0005` stay out. The run rolls back. Production is not migrated.

## Affected files

Phase 02 adds `app/backtesting/governance.py` and `btbs.governance_versions` as revision `0037`, after `0036_monitoring_lifecycles`. Later phases add provenance, evidence, eligibility, approval requests, transitions, and invalidations on `ResearchTables`. The simulations page in `app/api/btbs_page.py` gains a read-only section. `app/paper/account.py` is not wrapped. `app/strategy/registry.py` continues to refuse `VALIDATED`. No change under `app/blockchain/` adds a signer.

## Registry and provenance

- The stable id is the existing `btss.strategies.id`.
- The immutable version key is that id plus the stored version string plus the source digest taken at record time.
- Features, eligibility, entry, and exit are copied from the hypothesis when a dataset is bound, and stay empty on the version row when no hypothesis is stored.
- Subnet eligibility stays the strategy's stored text. No subnet is added.
- The execution assumption is `runtime-quote-v1` only when a comparison stores that model. Otherwise it stays empty.
- The risk dependency is the count of `APPROVE` decisions. Today that count is 0.
- The owner column stores the operator argument. It does not store a fabricated person.

## Approval and authorization

- Roles stay `viewer` and `admin`. A viewer cannot write an approval.
- Eligibility is `ineligible` or, later, `eligible`. Approval states are `pending`, `approved`, `refused`, and `revoked`.
- This mission writes `pending` only.
- The approver must differ from the requester. With one stored admin, the request stays `pending`.
- An approval does not carry to a new source digest.
- A revoked or expired approval cannot be reused. No expiry date is invented; the column stays empty and an empty expiry does not count as approved.

## Promotion eligibility

Policy version `m15-eligibility-v1`. Gates are the eight Mission 12 checks plus the governance version status. `unverifiable` blocks eligibility. `cross_subnet` stays false until a comparison stores per-subnet results. A passing eligibility row would still leave the approval `pending`.

## Lifecycle and invalidation

- Governance states allowed by the check: `DRAFT`, `RESEARCH`, `RESEARCH_VALIDATED`, `PENDING_APPROVAL`, `PAPER_APPROVED`, `PAPER_ACTIVE`, `WATCH`, `REDUCED`, `SUSPENDED`, `RETIRED`.
- The code writes `RESEARCH`.
- `SUSPENDED` has no outbound transition in this mission.
- An unverifiable code hash invalidates eligibility. It does not change `btss.strategies.status`.
- Mission 14 `CANDIDATE` rows are left as monitoring history. They are not relabeled as approval.

## Acceptance criteria

- Phase 02 stores twelve `unverifiable` versions, returns the same rows on a second call, and leaves all twelve strategies `RESEARCH`.
- Phase 03 stores `not_reproduced` with the dataset checksum and an empty fee rate.
- Phase 04 stores `blocked` for a ready hypothesis and writes no approval for `mean_reversion`.
- Phase 05 stores `ineligible` and does not call `promote`.
- Phase 06 stores `pending`, refuses a blank operator, and opens no paper account.
- Phase 07 writes `RESEARCH`, refuses `PAPER_ACTIVE`, and refuses reactivation.
- Phase 08 stores one invalidation and a second call adds no row.
- Phase 09 shows those stored words, withholds a missing P&L, and refuses POST.
- Phase 10 passes the new tests and the prior acceptance files, then rolls back to empty governance tables. Head is the new revision. Quotes stay 6. Runs stay 2. `execution_enabled` stays false.

## Testing

Each phase test builds its dataset inside a transaction on `btis_test`, asserts the status above, and rolls back. The tests do not open a chain socket. They do not set `VALIDATED`. They do not call `open_account`. Schema tests that expect revision `0005` are not run.

## Sequence

02 versions, 03 provenance, 04 evidence, 05 eligibility, 06 approval, 07 lifecycle, 08 invalidation, 09 page, 10 acceptance. Each phase starts only after the previous one is approved.
