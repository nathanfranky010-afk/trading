# Mission 38 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0295_reliability_assurance`. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No adversarial test was run. No account was opened. No grant was changed. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused.

A clear signing scan is not a security certificate. An empty incident table is not a quiet system. An ungated paper-account function is a recorded finding, and this audit does not wrap it.

## Inventory

| Control | Stored state | What a later security phase can use |
| --- | --- | --- |
| Identities | One row in `auth.users`. Database roles `btis_migrate`, `btis_reader`, and `btis_writer` are present. None is a superuser. | The role split. No username, password hash, or token hash is recorded here. |
| Agents | Agent contracts 0. | No tool, no budget, and no self-approval path is stored. |
| BTRS / BTPS / BTES | Risk policies 0. Paper accounts 0. Execution orders 0. | No decision to forge and no ledger event to duplicate. |
| Data | One gap of 5,301 blocks after 9,544,049. Data certifications 0. Features 0. `app/blockchain` has no genesis check. Supported specs remain `{491, 492, 493}`. | The hole and the missing certificate. |
| Supply | `pyproject.toml` pins `bittensor==11.3.0`. No lockfile, SBOM, or workflow is stored from earlier supply readings. Vulnerability count stays unknown. | The pin. No vulnerability count is invented. |
| Signing boundary | `signing_offenders()` scans `blockchain`, `paper`, `risk`, and `execution`. It does not scan `backtesting` or `api`. | A scoped static scan. It is not a certificate. |
| Paper opening | `open_account` sets `execution_enabled` false and does not consult `ResearchApproval`. | The finding. This audit does not change the function. |
| Monitoring | Operational incidents 0. Security assurance rows 0. Reliability assurance rows 0. `governance_versions` is absent. | Empty evidence. Missing telemetry is not healthy. |
| Page | `/btbs` ends at Operational reliability. Unsigned requests return to sign-in. POST `/btbs` stays 405. | The existing Security assurance section stays separate. |

## Verified prior missions

The recorders exist. Their committed research rows are 0 unless the inventory says otherwise. This audit did not recompute them.

| Missions | Verified in code | Security meaning |
| --- | --- | --- |
| 10 and 16 | The signing scan and certification registry exist. Stored certification results are 0. | A scan of four packages is not full-system acceptance. |
| 12–23 | Promotion, paper release, and learning stay fail-closed. `reactivate` refuses without an approval. | No human approval is stored to replay or forge. |
| 24–27 | Agents stay uncontracted and grant no tool. Quality assurance, telemetry, and recovery stay fail-closed. Incidents are not written by `health.check`. | An agent cannot certify itself. An empty incident log is not containment. |
| 28 | `zero_trust.py` leaves threat `NOT_EVALUATED`, identity `not_authorized`, supply `NOT_EVALUATED`, RPC `FAIL`, governance `not_authorized`, testing `not_run`, and assurance `not_authorized`. | That reading is not reopened or upgraded here. |
| 29–30 | Performance and release stay fail-closed. No lockfile or deployed unit is a supply certificate. | No build fingerprint is stored. |
| 31–37 | Data, execution, portfolio, monitoring, lifecycle, integration, and reliability assurance stay `not_authorized`. | None of those certificates is a security acceptance. |

`app/backtesting/zero_trust.py`, `certification.py`, `app/execution/unsigned.py`, `app/paper/account.py`, and `app/auth/` stay as they are. Mission 38 must not overwrite them.

## What the current boundaries actually do

`app/execution/unsigned.py` refuses when `execution_enabled` is true. Execution orders are 0. The signing scan looks for submit and signing names inside the four packages listed above. This audit did not treat a clear result as proof that `backtesting` and `api` are in scope.

`open_account` can insert a paper account without a research approval. Paper accounts are 0 because nothing called it. `promote` still requires an approved review, and approvals are 0. The two paths are not the same gate.

`record_permission` in the agent module stores `refused` when recomputed, with no tool granted. Agent contracts are 0, so that refusal is not committed. No agent identity is stored.

Authentication requires a secret of at least 32 characters. This audit did not read or print the secret. The research page redirects an unsigned request to sign-in. That is an authentication redirect, not a zero-trust certificate.

`health.check` does not record an incident. Operational incidents are 0. A security event has nowhere stored to become a containment record.

## Missing security controls

1. No versioned threat model names assets, trust boundaries, actors, or attack paths.
2. No least-privilege certificate covers the human user, the three database roles, or a service identity.
3. No agent contract, tool boundary, or separation-of-duties review is stored.
4. BTRS has no policy. `open_account` does not consult a research approval. That direct path is not closed.
5. Chain evidence is not certified. The hole remains. Genesis is not checked. Features and strategy code hashes do not form a lineage.
6. No API injection test, rate limit, or audit-record protection test is stored. POST `/btbs` is rejected, and that single route is not an application-security certificate.
7. No lockfile, vulnerability count, or build fingerprint is stored. The dependency pin is not a scan.
8. The signing scan is clear only inside its four packages. The paper ledger is empty, so ledger integrity was not demonstrated.
9. Security monitoring has no incident. Missing telemetry is not healthy.
10. No adversarial test was run. A clear scan is not fault injection.
11. No finding is independently remediated. The ungated account path remains.
12. `/btbs` has no security-acceptance section. Security assurance remains the Mission 28 section.

## Root causes

1. Mission 28 recorded the zero-trust reading and left it `not_authorized`. This mission must not overwrite that module or restamp it as accepted.
2. Paper opening and paper promotion were written as different gates. Promotion checks an approval. `open_account` does not.
3. The signing scan was scoped to four packages. Widening it is a separate change and is not done in this audit.
4. Collection stopped at the hole. Evidence integrity cannot pass while that gap and the missing data certificate remain.
5. Agents, incidents, and governance versions were left empty. There is no reviewer and no containment record.
6. Supply-chain files were never added. A vulnerability count would be invented.

## Proposed architecture

New module `app/backtesting/security_acceptance.py`. It records measurements. It does not call `open_account`, `promote`, `evaluate`, `reactivate`, `health.check`, or `incidents.record`. It does not wrap `open_account`, widen the signing scan, change a grant, or invent a vulnerability count, a threat score, or a likelihood.

Chain:

`record_acceptance_threat` → `record_acceptance_identity` → `record_acceptance_agents` → `record_acceptance_risk` → `record_acceptance_evidence` → `record_acceptance_application` → `record_acceptance_supply` → `record_acceptance_boundary` → `record_acceptance_monitoring` → `record_acceptance_adversarial` → `record_acceptance_remediation` → `record_acceptance_certificate` → page → `record_acceptance_recertification` → `record_acceptance_assurance`

Every row uses `execution_enabled` false and `result_is_performance` false. Evidence must not contain `://` or `CERTIFIED`. A blank operator raises `ConfigError`. A paper account or a `VALIDATED` strategy raises `ConfigError` containing `acceptance`. Duplicate `rule_version` returns the stored row. New tables use `ResearchTables`. NULL stays NULL. No username, password hash, token hash, or secret is stored.

The spec severity words are not stored as a score. The risk reading stays `FAIL` while `open_account` does not consult `ResearchApproval`. That is the acceptance-blocking observation. This mission does not patch it.

| Phase | Version | State | Table | Revision |
| --- | --- | --- | --- | --- |
| 02 | `m38-threat-v1` | `NOT_EVALUATED` | `btbs.acceptance_threats` | `0296_acceptance_threats` |
| 03 | `m38-identity-v1` | `NOT_EVALUATED` | `btbs.acceptance_identities` | `0297_acceptance_identity` |
| 04 | `m38-agents-v1` | `refused` | `btbs.acceptance_agents` | `0298_acceptance_agents` |
| 05 | `m38-risk-v1` | `FAIL` | `btbs.acceptance_risk` | `0299_acceptance_risk` |
| 06 | `m38-evidence-v1` | `FAIL` | `btbs.acceptance_evidence` | `0300_acceptance_evidence` |
| 07 | `m38-application-v1` | `NOT_EVALUATED` | `btbs.acceptance_application` | `0301_acceptance_application` |
| 08 | `m38-supply-v1` | `NOT_EVALUATED` | `btbs.acceptance_supply` | `0302_acceptance_supply` |
| 09 | `m38-boundary-v1` | `NOT_EVALUATED` | `btbs.acceptance_boundary` | `0303_acceptance_boundary` |
| 10 | `m38-monitoring-v1` | `unknown` | `btbs.acceptance_monitoring` | `0304_acceptance_monitoring` |
| 11 | `m38-adversarial-v1` | `not_run` | `btbs.acceptance_adversarial` | `0305_acceptance_adversarial` |
| 12 | `m38-remediation-v1` | `not_authorized` | `btbs.acceptance_remediation` | `0306_acceptance_remediation` |
| 12b | `m38-certification-v1` | `not_authorized` | `btbs.acceptance_certifications` | `0307_acceptance_certs` |
| 13 | page | read-only | none | none |
| 14 | `m38-recertification-v1` | `unknown` | `btbs.acceptance_recertification` | `0308_acceptance_recert` |
| 15 | `m38-assurance-v1` | `not_authorized` | `btbs.acceptance_assurance` | `0309_acceptance_assurance` |

`0309_acceptance_assurance` revises `0308_acceptance_recert`. The certification and recertification revision names are shortened so they fit the 32-character alembic version column. Each upgrade grants writer DML, reader SELECT, and writer sequence use. Downgrade refuses when rows exist.

Phase 02 stores no asset inventory and no likelihood. State stays `NOT_EVALUATED`.

Phase 03 stores user count 1 and non-superuser role count 3. It does not store a name or a secret. State stays `NOT_EVALUATED`.

Phase 04 stores agent contracts 0, tools granted false, and self-certified false. State stays `refused`.

Phase 05 stores risk policies 0 and `approval_checked` false, because `open_account` does not mention `ResearchApproval`. State stays `FAIL`. The function is not wrapped.

Phase 06 stores the measured gap, genesis checked false, data certifications 0, and feature rows 0. State stays `FAIL` while `gap_blocks` is positive. The test asserts 9,544,049 and 5,301.

Phase 07 stores an injection test as not run. State stays `NOT_EVALUATED`. No grant is changed.

Phase 08 stores the observed pin `bittensor==11.3.0`, lockfile absent, and vulnerability count NULL. State stays `NOT_EVALUATED`.

Phase 09 stores `scan_clear` true, execution orders 0, and paper accounts 0. State stays `NOT_EVALUATED`. Evidence says a clear scan is not a security certificate.

Phase 10 stores incident rows 0. State stays `unknown`. Evidence says missing telemetry is not healthy.

Phase 11 stores `not_run`. The signing scan is consulted only to record that it is clear. No fault is injected. This `not_run` is visible on the page. Recertification and assurance stay off the page.

Phase 12 stores fixes verified false and reviewer count 0. State stays `not_authorized` while the risk reading is `FAIL`.

Phase 12b runs only after risk and evidence are `FAIL` and remediation is `not_authorized`. Certified stays false. Reviewer count is 0. Expiry stays empty. Evidence says this reading does not certify security, and it must not contain `CERTIFIED`.

Phase 13 adds a read-only Security acceptance section on `/btbs` after Operational reliability. The title is distinct from Security assurance. Empty text is `No stored security acceptance.` The reader stops before recertification and assurance. The section shows `NOT_EVALUATED`, `refused`, `FAIL`, `unknown`, `not_run`, and `not_authorized`. It does not show `CERTIFIED`, `HEALTHY`, or `m38-assurance`. `No stored security assurance.` remains. POST `/btbs` stays 405. The research server is restarted only so the new section can load.

Phase 14 stores `unknown`. Certificate present stays false. Expiry stays empty. No renewal is issued.

Phase 15 stores `not_authorized` through `record_acceptance_assurance`. Certified stays false. `authorizes_live` stays false. Scope is `research database`. Evidence says this reading does not certify security and does not authorize live trading. The page test runs before this migration exists.

## Identity and agents

Identity counts the user row and the three non-superuser roles. It does not print identifiers. Agents stay `refused` with no contract and no tool. Self-certification stays false. No prompt is sent to an agent.

## BTRS and human approval

The risk reading records that no policy exists and that `open_account` does not consult `ResearchApproval`. Direct calls remain possible. This mission does not close that path and does not add a bypass. `reactivate` remains refused. No approval row is inserted, so none can be replayed.

## Data, ledger, and execution

Evidence stays `FAIL` while the hole remains and the data certificate is absent. The boundary reading records a clear four-package scan and an empty ledger. It does not extend the scan and does not open an account to demonstrate idempotency.

## API, database, and supply chain

Application security stays `NOT_EVALUATED`. No injection payload is sent. Grants are not altered. Supply chain stores the known pin and a NULL vulnerability count. No CVE list is invented. No secret file is opened.

## Adversarial testing and incidents

The adversarial reading is `not_run`. A clear scan is not fault injection. Monitoring stays `unknown`. No incident is created and no workflow is resumed.

## Remediation and certification

Remediation stays `not_authorized` because the risk finding is still `FAIL` and no reviewer is stored. The certificate does not pass while that finding remains. Recertification stays `unknown`. Assurance does not authorize live trading.

## Affected files

- `app/backtesting/security_acceptance.py`
- `app/database/models/btbs.py`, appended after `ReliabilityAssurance`
- `migrations/versions/0296_acceptance_threats.py` through `0309_acceptance_assurance.py`
- `app/api/btbs_read.py` and `app/api/btbs_page.py`
- `tests/test_mission38_*.py`
- `docs/mission38/` and `docs/PROGRESS.md`
- Alembic equality pins for Missions 13–38, excluding tests that still expect `0005_btbs_schema`

Not changed: `zero_trust.py`, `certification.py`, `account.py`, `unsigned.py`, auth, collectors, grants, and deployment units.

## Acceptance criteria

- Head on `btis_test` is `0309_acceptance_assurance` after the last test upgrades.
- The new acceptance tables are 0 after rollback.
- Paper accounts, risk policies, agent contracts, execution orders, and `VALIDATED` strategies stay 0.
- `open_account` still does not consult `ResearchApproval`.
- The signing-scan package tuple stays `blockchain`, `paper`, `risk`, and `execution`.
- Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049.
- Operational incidents stay 0. `governance_versions` stays absent.
- `execution_enabled` stays false on every new row. Evidence contains neither `://` nor `CERTIFIED`. No username or secret is stored.
- The page section is `Security acceptance`. Empty text is `No stored security acceptance.` `No stored security assurance.` remains. POST `/btbs` stays 405.
- Acceptance runs the Mission 38 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, then rolls back.
- `tests/test_mission13_page.py` and the schema tests that expect `0005_btbs_schema` stay unchanged. `tests/test_service_recovery.py` is not run.
- No `open_account`, no grant change, no injected fault, and no broadcast.

## Open questions

1. `open_account` remains ungated. Recording the finding is the mission. Closing it is not included.
2. The signing scan stays on four packages. `backtesting` and `api` stay outside that tuple.
3. The writer role's existing table grants are not reprinted and are not changed.
4. Vulnerability count stays NULL. No advisory database is queried.
5. Mission 39 is not started.
