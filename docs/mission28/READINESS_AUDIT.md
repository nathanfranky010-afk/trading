# Mission 28 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0164_recovery_security`. No implementation file was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No secret value was read into this report. Production was not migrated. Archive job 109 was left paused. The research server on 127.0.0.1:8766 was left running.

There is no zero-trust policy, no workload identity, and no security-assurance module. A clear signing scan is not a certification. An empty incident table is not proof that nothing failed.

## Inventory

| System | Stored state | What security can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, one gap of 5,301 blocks after 9,544,049. Specs 491, 492, and 493 are the parser suite. No stored block has spec 494. Job 109 is `paused` at cursor 9,544,050. Operational incidents are 0. `archive_mode` is off. | Finalized-header ingest, parent-hash rewind, and the spec gate. No genesis-hash check is stored. |
| BTAS | Analytics tables live in `btis`. Candle checkpoint 9,555,569 is 2,904 blocks behind live block 9,558,473. Regime rows 0. Correlation rows 0. | Checkpoints. A later candle is not a point-in-time feature for an earlier block unless `point_in_time` drops it. An unstamped candle stays visible. |
| BTSS | Twelve strategies, all `RESEARCH`. Every `code_hash` is `0`. 1,536 signals, all `UNVALIDATED`. | Unvalidated signals. A hash of `0` is not a replayable digest. |
| BTBS | Recovery rows, agent contracts, certification results, quality-governance rows, and telemetry rows are 0. `btbs.governance_versions` is absent. | Fail-closed readings when recomputed. No committed assurance row. |
| BTRS | 0 policies and 0 decisions. | The reject path. A research row cannot write `APPROVE`. |
| BTPS | 0 accounts, entries, orders, and fills. | Unique refs and unique fills. `open_account` does not read an approval. |
| BTES | 0 orders. The signing scan covers `app/blockchain`, `app/paper`, `app/risk`, and `app/execution`. | No dry-run fill and no chain fill. The scan does not cover `app/backtesting` or `app/api`. |
| Auth | One user, role `admin`. Roles allowed by the table are `viewer` and `admin`. Two API tokens; one is revoked; both have an expiry. | Password hashes and token hashes. No workload identity. |

Database roles are `btis_migrate`, `btis_reader`, and `btis_writer`. None is a superuser. This read connected as `btis_migrate`. `btis_reader` has no `INSERT` on `btbs`. `btis_writer` has `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on `auth.users`. There is no recovery role and no security role.

`app/api/auth_web.py` requires a signed-in user except the sign-in pages. `auth=None` is the test-suite switch and makes the local principal an admin. Admin-only paths are `/docs`, `/redoc`, `/openapi.json`, and `/admin`. A signed-in viewer can read the research pages. POST `/btbs` stays 405. Sign-in throttles 5 failures for 15 minutes in the web process. Sessions last 12 hours. `secure_cookie` defaults to false. `BTIS_AUTH_SECRET` must be at least 32 characters before the web apps start. This audit did not print that secret.

`app/config/loader.py` refuses secret-named keys in YAML. `app/core/redaction.py` hides URL userinfo, bearer tokens, and obvious key assignments. `pyproject.toml` pins `bittensor==11.3.0` and leaves the other dependencies as ranges. No lockfile, SBOM, or GitHub workflow is in the repository. A passing scan is not stored.

`app/backtesting/research_agents.py` stores `tools_granted` false when recomputed. No agent contract row is committed. `reactivate` raises `approval`. Mission 27 recovery security is `refused` when recomputed and grants no restore right. Mission 16 governance is `FAIL` when recomputed because `governance_versions` is absent and `open_account` does not read an approval.

## Missions 12–27

| Mission | What is implemented | What this read shows |
| --- | --- | --- |
| 12–15 | Gap rejection, empty-ledger monitoring, and a governance audit. | Datasets are 0. `governance_versions` is absent. |
| 16 | Certification. Signing isolation can pass. The governance gate fails. | Certification rows are 0. The decision path stays `FAIL` when recomputed. |
| 17–23 | Operations through learning, fail-closed when recomputed. | Those committed rows are empty. |
| 24 | Agent roles abstain. No tool is granted. | Agent contracts are 0. |
| 25 | Quality governance stays `FAIL`. `CERTIFIED` stays unwritten. | Quality rows are 0. |
| 26 | Security monitoring stays `refused`. A clear scan grants no tool. | Telemetry rows are 0. |
| 27 | Recovery security stays `refused`. No restore right is granted. | Recovery rows are 0. |

## Root causes

1. Identities are one admin and two database roles with broad DML. There is no workload identity, no default-deny policy, and no permission expiry for a service.
2. `btis_writer` can change `auth.users`. A research writer is not separated from account administration.
3. Sign-in protects routes. It does not authorize an object. A viewer and an admin share the research read plane after the admin-only paths.
4. The signing scan is limited to four packages. It does not prove `app/backtesting` or `app/api` stay free of a signer. A clear scan is not stored as certification.
5. No lockfile, SBOM, or CI gate is present. `bittensor` is pinned. The other dependencies are ranges. No vulnerability count is stored, and this plan does not invent one.
6. Agent tool grants are absent because no contract row is committed. There is no tested prompt-injection control.
7. Chain trust is the spec-name `node-subtensor` and specs 491, 492, and 493. No genesis check is stored. The gap of 5,301 blocks remains. Job 109 stays paused.
8. BTRS has no stored policy. `open_account` does not read an approval. `reactivate` raises `approval`. Recovery cannot revive an authority that was never stored, and it also cannot prove a revocation survived a restore.
9. Incidents, telemetry security, and recovery security are 0. Missing security telemetry is unknown, not healthy.
10. No adversarial test has been recorded. Login throttling is process-local. `secure_cookie` defaults to false on the localhost research server.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after revision `0164_recovery_security`. The module is `app/backtesting/zero_trust.py`. No agent framework is imported. `execution_enabled` stays false. No signer is added. Production is not migrated. systemd is not installed. Job 109 is not restarted. No secret value is written. `open_account`, `promote`, `bind`, `collect`, `rewind_above`, and `incidents.record` are not called. No strategy becomes `VALIDATED`. No likelihood, impact score, vulnerability count, permission TTL, or confidence is invented. BTRS, Mission 16 certification, Mission 25 governance, Mission 26 security, and Mission 27 recovery stay in control. Evidence text must not contain `://` or a credential.

Phase 02 records the threat inventory at `m28-threat-v1`. The state is `NOT_EVALUATED`. Assets are the stored counts. Likelihood and impact stay empty. A second call returns the same row.

Phase 03 records identity at `m28-identity-v1`. The state is `not_authorized`. Workload identities stay 0. The stored roles remain `viewer` and `admin`. No new grant is written. Permission expiry stays empty. A second call returns the same row.

Phase 04 records isolation at `m28-isolation-v1`. The state is `NOT_EVALUATED`. Schema names are not treated as a network policy. No execution capability is granted. A second call returns the same row.

Phase 05 records secrets at `m28-secrets-v1`. The state is `unverified`. No secret value is stored. YAML rejection and log redaction are cited as code facts. `execution_enabled` stays false. A second call returns the same row.

Phase 06 records supply chain at `m28-supply-v1`. The state is `NOT_EVALUATED`. The lockfile and the SBOM stay absent. `bittensor==11.3.0` is cited. No vulnerability count is invented. A passing scan is not claimed. A second call returns the same row.

Phase 07 records agent security at `m28-agent-v1`. The state is `refused`. Agent contracts stay 0. No tool is granted. Untrusted text does not change that result. A second call returns the same row.

Phase 08 records data and API security at `m28-data-v1`. The state is `NOT_EVALUATED`. Sign-in and the admin path list are cited. Object authorization and tamper evidence stay absent. The writer grant on `auth.users` stays a recorded fact. A second call returns the same row.

Phase 09 records RPC trust at `m28-rpc-v1`. The state is `FAIL`. Supported specs stay 491, 492, and 493. The measured gap stays visible. No genesis check is fabricated. Job 109 stays paused. A second call returns the same row.

Phase 10 records control-plane protection at `m28-governance-v1`. The state is `not_authorized`. Risk decisions and paper accounts stay 0. `reactivate` raises `approval`. `open_account` is not called and is not wrapped. A second call returns the same row.

Phase 11 records security monitoring at `m28-monitoring-v1`. The state is `unknown`. Incidents, telemetry security, and recovery security stay 0. No severity is invented. A second call returns the same row.

Phase 12 records adversarial testing at `m28-testing-v1`. The state is `not_run`. No injection is sent. No database is dropped. The signing scan may be clear, and a clear scan is not a completed adversarial test. A second call returns the same row.

Phase 13 adds a read-only Security assurance section on `/btbs` after Disaster recovery. An empty section says `No stored security assurance.` A stored section shows `NOT_EVALUATED`, `not_authorized`, `unverified`, `refused`, `FAIL`, `unknown`, and `not_run`. POST stays 405. The research server is restarted only so that section can load. The section does not show the certification reading.

Phase 14 records assurance at `m28-assurance-v1`. The state is `not_authorized`. Certification stays false. Scope stays the research database. No live-trading authority is written. A second call returns the same row.

Phase 15 runs the Mission 28 tests with the Mission 16 certification tests and the isolation scan, then rolls back. Schema tests that expect revision `0005` stay out. Older alembic assertions in the Mission 13 through 28 tests are repinned to the final head. Job 109 is left as it is.

## Affected files

Phase 02 adds `app/backtesting/zero_trust.py` and `btbs.security_threats` as the next revision after `0164_recovery_security`. Later phases add identity, isolation, secrets, supply, agent, data, RPC, governance, monitoring, testing, and assurance rows on `ResearchTables`. The simulations page gains a read-only section. `app/auth/`, `app/paper/account.py`, `app/backtesting/lifecycle.py`, `app/blockchain/`, `pyproject.toml`, and the archive worker are not rewritten.

## Threat model

Protected assets are the block archive, the unvalidated signals, the empty paper journal, the auth hashes, and the fail-closed certification path. Actors are the one admin, a signed-in viewer, the database roles, and an untrusted chain response. Entry points are the research HTTP routes, the collector, and the backtest command. This phase does not rank likelihood or impact with a number. Residual risk stays unmeasured.

## Permission boundaries

A new identity row does not grant a role. `viewer` and `admin` stay the only auth roles. `btis_reader` stays select-only on the research tables. No statement in the new module uses `session.execute`. Agent tools stay ungated because none are granted. Recovery stays `refused` when recomputed and does not become an authorization path.

## Agent, API, database, and RPC controls

Agent evidence records zero contracts and zero tools. API evidence records sign-in, the admin path list, and POST 405 on `/btbs`. Database evidence records the writer DML grant on `auth.users` and does not change it. RPC evidence records the supported spec set, the measured gap, and the paused job. Endpoint URLs are not copied into evidence.

## Governance and execution safety

`execution_enabled` stays false on every new row. No private key is requested. BTRS is not given a policy. `open_account` is not called. `reactivate` still raises `approval`. Assurance does not write `CERTIFIED` and does not authorize live trading.

## Independent testing

Each phase has one rolled-back test on `btis_test`. The adversarial phase records `not_run` and does not send an injection payload. Phase 15 runs the Mission 28 tests, the Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` stay out. `tests/test_service_recovery.py` stays out. `tests/test_mission13_page.py` is not rewritten.

## Acceptance criteria

- The threat inventory stays `NOT_EVALUATED`. Likelihood and impact stay empty.
- Identity and control-plane protection stay `not_authorized`. Workload identities stay 0. Paper accounts and risk decisions stay 0.
- Isolation, supply chain, and data controls stay `NOT_EVALUATED`. No lockfile and no SBOM are invented.
- Secrets stay `unverified`. No secret value is stored.
- Agent security stays `refused`. No tool is granted.
- RPC trust stays `FAIL` while the gap of 5,301 blocks after 9,544,049 remains. Job 109 stays paused at cursor 9,544,050.
- Security monitoring stays `unknown`. Adversarial testing stays `not_run`. Assurance stays `not_authorized`.
- Strategy statuses stay `RESEARCH`. `execution_enabled` stays false. The page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405.

Mission 29 is not started.
