# Mission 30 Phase 01 audit

Read on 2026-11-23 from `btis_test`, revision `0189_performance_assurance`. The inspected source commit is `be7cb431a4f3c6236ca11911560a489620d3c967`. The worktree was clean. That commit is an observation of this audit. It is not a release artifact identity. No application code, migration, configuration, test, or deployment state was changed. `execution_enabled` stays false. The chain was not signed or broadcast. No secret value was read into this report. `/etc/btis/btis.env` and the project `.env` were not opened. Production was not migrated. Archive job 109 was left paused. No backup, restore, rollout, or release simulation was run.

There is no platform release manifest, no locked dependency set, no build artifact, and no independent release certification. A Mission 22 paper release, a Mission 16 certification result, and a Mission 28 security assurance row are different objects. Their committed counts are 0. Technical readiness does not authorize deployment or live trading.

## Inventory

| System | Stored state | What a later release phase can use |
| --- | --- | --- |
| BTIS | 11,259 blocks, 9,541,914 through 9,558,473. Specs 491 = 408, 492 = 1,787, 493 = 9,064. Spec 494 = 0. Parent hashes null = 0. One gap of 5,301 blocks after 9,544,049. Job 109 is the only collection job and is `paused` at cursor 9,544,050. Checkpoint `backfill_109` is 9,544,049. `live_blocks` is 9,558,473. Events 2,287,042. Extrinsics 188,632. Pool snapshots 1,452,411. One runtime-upgrade row goes from spec 491 to spec 492 at block 9,542,322. | Finalized collection, supported specs `{491, 492, 493}`, and the visible gap. No release manifest binds this range. |
| BTAS | Analytics checkpoints for trades, candles, flows, whales, anomalies, liquidity, market overviews, and subnet analysis are all 9,555,569. That is 2,904 blocks and 576,932 events behind `live_blocks`. Candles 90,112. Market transactions 13,220. Liquidity estimates 6: 1 null `price_impact`, 5 zeros. Regimes 0. Correlations 0. Technical indicators 0. Trading features 0. There is no `btas` schema. BTAS tables live in `btis`. | Incremental checkpoints. The feature builder is not on the analytics pass. No feature contract is certified for a release. |
| BTSS | 12 strategies, all `RESEARCH`. 12 versions, every `code_hash` is `0`. 1,536 signals, all `UNVALIDATED`, and all 1,536 have a null expiry. Watermark `btss_registry` is 9,555,569. | The publish watermark. No strategy is `VALIDATED`. No signal contract is bound to a release. |
| BTBS | 2 completed runs, ids 80 and 82. Both have `execution_enabled` false and `result_is_performance` false. Campaigns, certification results, agent contracts, quality benchmarks, telemetry contracts, recovery requirements, recovery backups, security threats, security assurance, and performance rows are 0. `btbs.governance_versions` is absent. `learning_costs` is a research-calibration table and has 0 rows. | Deterministic seeds on the run row. Those runs are not deployment evidence. |
| BTRS | 0 policies and 0 decisions. | The in-process reject path. No decision is available to bind to a release policy version. |
| BTPS | 0 accounts, entries, orders, and fills. | Journal replay and reconciliation on each append. The journal is empty, so no ledger is available to reconcile for a release. |
| BTES | 0 orders. Unsigned preparation refuses a signature and refuses `execution_enabled`. | The dry-run gate. No prepared call is stored. |
| Auth | 1 user. Roles stay `viewer` and `admin`. | No workload identity and no release approver. This audit did not print the user. |
| Release engineering | No release identity, build, configuration fingerprint, compatibility matrix, migration manifest, quality-gate package, independent certification, rollout stage, post-deploy verification, platform rollback, or recertification row exists. | The fail-closed readings from Missions 16 and 22–29. None of them is a platform release. |
| PostgreSQL | Server 14.24. Database size 4,768,476,507 bytes. Largest relation `subnet_pool_snapshots_b0009000000` is 2,259,542,016 bytes. Events partition 619,798,528 bytes. Extrinsics partition 292,962,304 bytes. `shared_buffers` 16,384 × 8 kB. `effective_cache_size` 524,288 × 8 kB. `work_mem` 4,096 kB. `maintenance_work_mem` 65,536 kB. `max_connections` 100. Autovacuum on. `track_io_timing` off. `pg_stat_statements` is absent. `wal_level` replica. `archive_mode` off. `pg_stat_archiver.archived_count` is 0. `data_checksums` off. 401 visible relations have `n_live_tup` 0, `n_dead_tup` 0, and no analyze or autovacuum timestamp. Indexes: auth 5, btis 290, btss 20, btbs 360, btrs 6, btps 16, btes 8. Total 705. | The measured head and the backup facts above. No migration manifest and no dump are stored. |
| Build | `pyproject.toml` names the package `btis` version `0.1.0` and pins `bittensor==11.3.0`. Other dependencies are ranges. No lockfile, SBOM, GitHub workflow, release tag, or artifact hash is in the tree. | The pin and the absence of a lock. A pin is not a reproducible build. |
| Processes | The research server is running on 127.0.0.1 port 8766. Live, backfill, analytics, paper, and backtest workers are not running. The unit files under `deployment/systemd/` are not installed. `/etc/btis/btis.env` is absent. The newest stored `live` health sample is 2026-11-22 02:17:41 America/New_York, with `database_ok` true. Operational incidents are 0. `operational_status` has 0 rows. | The service-mode gate in `app/workers/service.py`. No deployed artifact is running. |

Database roles are `btis_migrate`, `btis_reader`, and `btis_writer`. None is a superuser. This read connected as the migrate role. `btis_writer` still has `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on `auth.users`. That grant was not changed.

## Verified prior missions

The recorders below exist in code. Their committed rows are 0, so a page that only reads committed rows stays empty. This audit did not recompute them. Recomputing a recorder inserts a rolled-back research row. It does not create a release.

| Mission | Verified in code | Stored now | Release meaning |
| --- | --- | --- | --- |
| 12–15 | Gap rejection, dataset seal, and monitoring. Parent-hash freshness joins only `block_number - 1`, so the 5,301-block hole does not fail that check. | The hole is still the only gap. | A parent-hash healthy reading would not clear the gap. |
| 16 | `certify_latency` stores five latency requirements as `NOT_EVALUATED` with evidence `not measured`. `decide` returns `FAIL` while a critical requirement lacks `PASS`. | Certification rows are 0. | Research certification is not release certification. |
| 17 | Operations, promotion, and `app/backtesting/rollback.py` at `m17-rollback-v1`. | Those committed rows are empty. | That rollback is a strategy operation, not a platform deploy rollback. |
| 18–21 | Portfolio, stress, regime, and research orchestration. Resource budgets stay empty when recomputed. The workflow stays `not_scheduled`. | Campaigns are 0. | No research campaign is a release candidate. |
| 22 | `record_release` stores `REJECTED`. Every strategy `code_hash` must be `0`. The fingerprint hashes that rejected payload. It does not hash source bytes. The unwritten list includes `APPROVED`, `REVOKED`, and `EXPIRED`. | Paper-release rows are 0. | A rejected paper release is not a platform release, and those success words are not stored. |
| 23 | Learning governance stays `FAIL`. `learning_costs` forces `learned_impact` null. | Learning rows are 0. | Learning does not authorize a release. |
| 24 | Agent roles abstain. No tool is granted. Provenance stays unverified. | Agent contracts are 0. | An agent cannot certify or approve a release. |
| 25 | Quality benchmarks stay `NOT_EVALUATED`. A fabricated fixture is rejected. Governance stays `FAIL`. | Quality rows are 0. | No evidence package is eligible. |
| 26 | Telemetry stays `unknown` when recomputed. The service-objective reading leaves the objective and the error budget empty. | Telemetry rows are 0. | Missing telemetry is not a healthy deployment. |
| 27 | Backup stays `unverified`. Requirements leave RPO and RTO empty. No dump and no restore. Drills stay `not_run`. Authority stays `not_authorized`. | Recovery rows and backup rows are 0. `archive_mode` is off and `archived_count` is 0. | Migration safety has no verified backup. |
| 28 | Supply stays `NOT_EVALUATED` when the lockfile, SBOM, and workflows are absent. Assurance stays `not_authorized` with `certified` false. RPC trust stays `FAIL` while the gap remains. | Security rows are 0. | A clear signing scan is not a supply-chain attestation and does not authorize live trading. |
| 29 | Performance requirements through forecast stay `NOT_EVALUATED`. Ingestion stays `FAIL`. Schedule and assurance stay `not_authorized`. Cost stays `unverified`. Regression stays `unknown`. Load stays `not_run`. | Performance rows are 0. Head is `0189_performance_assurance`. | No benchmark is reproducible release evidence. |

`docs/ARCHITECTURE.md` describes four processes that share one database: live ingestion, backfill, analytics, and a read-only API. The unit files match that split and are not installed. `app/workers/service.py` holds a manual run to test mode unless `BTIS_MODE` is set. Test mode accepts only a database name ending in `_test`. Production mode requires `BTIS_PRODUCTION_APPROVED=yes` and refuses a `_test` name. `Settings.production_approved` defaults to false. `deployment/env/btis-production.env.example` sets `BTIS_PRODUCTION_APPROVED=no` and uses placeholder credentials. This audit did not copy that file into place and did not change the example.

`/btbs` is GET-only, so POST stays 405. The existing Release section is the Mission 22 paper release. An empty section says `No stored paper release.` The page ends at Performance.

## What already protects a release

`check_mode` refuses an unapproved production start and refuses a test database in production mode. A service must read `/etc/btis/btis.env`, and that file must be owner-only. The file is absent, so an installed unit would stop at configuration. The live unit restarts on failure and does not restart exit codes 65, 78, or 79. Exit 79 is the unsupported-runtime stop. Spec 494 is outside `PROFILES`.

`execution_enabled` is forced false on paper, risk, and execution writes. `prepare` refuses a signature and refuses `execution_enabled`. The signing scan covers `app/blockchain`, `app/paper`, `app/risk`, and `app/execution`. It does not cover `app/backtesting` or `app/api`. `open_account` does not read `ResearchApproval`. `reactivate` raises `approval`. Job 109 is paused. The research page does not start a run.

Connections used by live, backfill, the research API, health, and backtest are `NullPool`. Analytics uses the default pool. Health constants remain a 90-second heartbeat, a 180-second checkpoint stall, and a 10-block lag alert. `health.check` does not record an incident.

## Missing release capabilities

1. No immutable release identity binds source, dependencies, configuration, migrations, contracts, artifacts, and a target environment.
2. No lockfile, SBOM, CI attestation, or artifact hash exists. Package version `0.1.0` and the inspected commit are not a reproducible build.
3. No configuration fingerprint is stored. The live environment file is absent, so drift against a running production host cannot be measured.
4. No cross-module compatibility matrix is stored. Module schemas exist, and that is not an end-to-end contract test.
5. No migration manifest, isolated production dry-run, or post-migration check is stored. Backup rows are 0, archive mode is off, and data checksums are off.
6. Critical research, risk, paper, security, recovery, and performance gates have no committed pass. Certification results are 0.
7. No independent reviewer, expiry, or revocation is stored. Certification and deployment approval are not separate records because neither record exists.
8. No staged rollout, pause, abort, or post-stage verification is stored. The unit files are not installed, and this mission must not install them.
9. No post-deployment verification can confirm an artifact, because no artifact was deployed. The newest live health sample is from 2026-11-22.
10. No platform rollback eligibility is stored. Mission 17 rollback and Mission 27 recovery do not revive authority, and they also do not roll back a deploy that never happened.
11. No continuous recertification watch exists. Vulnerability count, certificate expiry, and performance regression stay empty.
12. The dashboard has no Release engineering section. The paper-release section must stay a separate section.

## Root causes

1. Missions 16–29 store fail-closed research readings. They were not a release pipeline, so their empty tables are the current evidence rather than a hidden production approval.
2. The repository has no lockfile, workflow, or artifact store. A later phase cannot verify a build that was never produced.
3. Production start is an environment gate, and the approved value is not set. The example file keeps it off. Reading or writing the real environment file would handle secrets, so this audit did not.
4. The archive job is paused at the gap. Ingestion compatibility and migration completeness cannot become a pass while that gap remains.
5. Analytics and strategy watermarks stop at 9,555,569 while `live_blocks` is 9,558,473. The workers that would close that lag are not running.
6. `btbs.governance_versions` is absent, strategy hashes are `0`, and paper accounts are 0. There is no approver and no virtual ledger to bind.
7. Backup and statement telemetry were left unverified on purpose. Filling RPO, RTO, percentiles, or a vulnerability count would invent a measurement.
8. `execution_enabled` is hard-false. A release shortcut that enables it, signs, or broadcasts would break the platform boundary.

## Proposed architecture

Stay on `btis_test`. New rows use `ResearchTables`, after `PerformanceAssurance` and revision `0189_performance_assurance`. The module is `app/backtesting/release_engineering.py`. `app/backtesting/paper_release.py`, `app/backtesting/certification.py`, `app/backtesting/rollback.py`, and `app/backtesting/performance.py` stay as they are. The new module records facts it can read and leaves every artifact hash, approver, expiry, and objective null. It does not call `certify_*`, `record_release`, `record_assurance`, `record_performance_assurance`, `collect`, `rewind_above`, `open_account`, `promote`, `bind`, `incidents.record`, `pg_dump`, or `pg_restore`. It does not import `bittensor`. It does not call `session.execute`. `execution_enabled` stays false. Evidence text must not contain `://` or a credential.

```text
record_release_identity → record_release_build → record_release_configuration
        → record_release_compatibility → record_release_migration → record_release_gates
        → record_release_certification → record_release_rollout → record_release_verification
        → record_release_rollback → record_release_recertification
        → page → record_release_simulation → record_release_assurance
```

The page reader stops before the simulation row and the assurance row. A second call returns the existing row. A blank operator is refused. A paper account or a `VALIDATED` strategy is refused. The success words `BUILT`, `TECHNICALLY_READY`, `CERTIFIED`, `APPROVED`, and `DEPLOYED` are not stored. A clear signing scan, an empty incident table, and a parent-hash healthy reading do not become a release pass.

Trust stays split. The research database is the only target scope. The operator who records a row is not an approver. `certified` and `authorizes_deployment` stay false on the certification row. `authorizes_live` stays false on the assurance row. `check_mode` remains the process gate, and this mission does not set `BTIS_PRODUCTION_APPROVED`. Agents gain no tool. Chain access stays read-only.

## Release contracts

Identity, `m30-identity-v1`, state `not_authorized`. No release id is minted beyond the rule version. Source revision, artifact hash, and approver stay null. `governance_versions` stays absent. Scope is `research database`.

Build, `m30-build-v1`, state `unverified`. The recorder sees package version `0.1.0`, the `bittensor==11.3.0` pin, and the absence of a lockfile, SBOM, and `.github/workflows`. Artifact hash and reproducibility stay null. `reproducible` stays false.

Configuration, `m30-config-v1`, state `NOT_EVALUATED`. The recorder reads the default `production_approved = false`, the example file phrase `BTIS_PRODUCTION_APPROVED=no`, and the absence of `/etc/btis/btis.env`. It does not open a secret file. `execution_enabled` stays false. Drift against a live host stays null.

Compatibility, `m30-compatibility-v1`, state `NOT_EVALUATED`. Schemas `auth`, `btis`, `btss`, `btbs`, `btrs`, `btps`, and `btes` are present. `btas` is absent. Supported specs stay `{491, 492, 493}`. Spec 494 count stays 0. The gap stays visible. Feature, indicator, risk, paper, and execution counts stay 0. No compatibility score is written.

Migration, `m30-migration-v1`, state `not_authorized`. The recorder stores the alembic head it observes, `archive_mode` off, archived count 0, data checksums off, and backup rows 0. `dry_run` stays false. `production_migrated` stays false. No dump is taken.

Gates, `m30-gates-v1`, state `FAIL`. Certification results, paper accounts, validated strategies, recovery requirements, security assurance, and performance assurance are 0. The gap and the paused job stay visible. `critical_passed` stays false. The word `BLOCKED` is not written, because no candidate was submitted.

Certification, `m30-certification-v1`, state `not_authorized`. It runs only after the gate row is `FAIL`. `certified` stays false. `authorizes_deployment` stays false. Reviewer count stays 0. Expiry stays null. Evidence must not contain `CERTIFIED`.

Rollout, `m30-rollout-v1`, state `not_authorized`. It runs only after certification is `not_authorized`. Installed unit count stays 0. Stage count stays 0. `deployed` stays false. No unit is installed and no worker is started.

Verification, `m30-verification-v1`, state `unknown`. It runs only after rollout is `not_authorized`. A missing deployed artifact stays unknown. The stored health sample may be cited. It is not marked healthy.

Rollback, `m30-rollback-v1`, state `not_authorized`. Eligibility stays false while backup rows are 0 and `deployed` is false. `authority_revived` stays false. `rewind_above` is not called.

Recertification, `m30-recertification-v1`, state `unknown`. Certificate expiry and vulnerability count stay null. No material-change pass is declared.

Simulation, `m30-simulation-v1`, state `not_run`. The signing scan must be clear, and the evidence says a clear scan is not a release simulation. No injection is sent, no database is dropped, and no fixture release is fabricated.

Assurance, `m30-assurance-v1`, state `not_authorized`. It runs only after simulation is `not_run`. Scope stays `research database`. `certified`, `authorizes_deployment`, and `authorizes_live` stay false. Evidence says this reading does not authorize live trading and does not contain `CERTIFIED`.

## Proposed phases

Phase 02 records identity at `m30-identity-v1` in `btbs.release_identities`, revision `0190_release_identities`. State `not_authorized`. A second call returns the same row.

Phase 03 records the build at `m30-build-v1` in `btbs.release_builds`, revision `0191_release_builds`. State `unverified`. No artifact is built.

Phase 04 records configuration at `m30-config-v1` in `btbs.release_configurations`, revision `0192_release_configurations`. State `NOT_EVALUATED`. No environment file is written.

Phase 05 records compatibility at `m30-compatibility-v1` in `btbs.release_compatibility`, revision `0193_release_compatibility`. State `NOT_EVALUATED`. No contract fixture is invented.

Phase 06 records migration safety at `m30-migration-v1` in `btbs.release_migrations`, revision `0194_release_migrations`. State `not_authorized`. Production is not migrated and no dump is taken.

Phase 07 records quality gates at `m30-gates-v1` in `btbs.release_gates`, revision `0195_release_gates`. State `FAIL`. Prior mission recorders are read, not executed.

Phase 08 records independent certification at `m30-certification-v1` in `btbs.release_certifications`, revision `0196_release_certifications`. State `not_authorized`. Deployment approval stays false.

Phase 09 records rollout at `m30-rollout-v1` in `btbs.release_rollouts`, revision `0197_release_rollouts`. State `not_authorized`. No service is started.

Phase 10 records post-deployment verification at `m30-verification-v1` in `btbs.release_verifications`, revision `0198_release_verifications`. State `unknown`.

Phase 11 records rollback readiness at `m30-rollback-v1` in `btbs.release_rollbacks`, revision `0199_release_rollbacks`. State `not_authorized`.

Phase 12 records recertification at `m30-recertification-v1` in `btbs.release_recertifications`, revision `0200_release_recertifications`. State `unknown`.

Phase 13 adds a read-only Release engineering section on `/btbs` after Performance. An empty section says `No stored release engineering.` A stored section shows `not_authorized`, `unverified`, `NOT_EVALUATED`, `FAIL`, and `unknown`. POST stays 405. The section does not show the simulation or the assurance reading. The paper-release section stays where it is. The research server is restarted only so the new section can load.

Phase 14 records the simulation at `m30-simulation-v1` in `btbs.release_simulations`, revision `0201_release_simulations`. State `not_run`.

Phase 15 records assurance at `m30-assurance-v1` in `btbs.release_assurance`, revision `0202_release_assurance`, only after the page test has run. State `not_authorized`. Acceptance then runs the Mission 30 tests, the Mission 16 certification and page tests, and `tests/test_mission10_isolation.py`, and rolls back. Schema tests that expect revision `0005` stay unchanged. `tests/test_mission13_page.py` is not rewritten. `tests/test_service_recovery.py` is not run. Older alembic assertions in the Mission 13 through 30 tests are repinned to the final head. Job 109 is left paused.

## Affected files

Phase 02 adds `app/backtesting/release_engineering.py`, the identity model in `app/database/models/btbs.py`, and revision `0190_release_identities`. Later phases add the build, configuration, compatibility, migration, gate, certification, rollout, verification, rollback, recertification, simulation, and assurance models on `ResearchTables`. The simulations page and `app/api/btbs_read.py` gain one read-only section. Grants stay writer DML, reader SELECT, and writer sequence. Downgrade refuses when rows exist.

These files are not rewritten: `app/collectors/`, `app/analytics/pipeline.py`, `app/processing/features.py`, `app/backtesting/runner.py`, `app/backtesting/paper_release.py`, `app/backtesting/certification.py`, `app/backtesting/rollback.py`, `app/risk/decision.py`, `app/paper/account.py`, `app/execution/`, `app/blockchain/`, `app/workers/service.py`, `pyproject.toml`, `deployment/`, and the archive worker. No systemd unit is installed. No production environment file is written.

## Migration, backup, and recovery

The only schema change in Phases 02–15 is the new research tables on `btis_test`. `upgrade head` commits those empty tables, and the phase tests roll the inserted rows back. That is the isolated migration already used by Missions 16–29. It is not a production dry-run. Production `btis` is not migrated.

Backup readiness stays the measured fact: archive mode off, archived count 0, data checksums off, backup rows 0. The migration row records that fact and stays `not_authorized`. Forward recovery and restore stay unrun. Rollback eligibility stays false, so a later rollback cannot revive an approval that was never stored.

## Quality gates

The gate row fails closed while any of these remain true: the block gap exists, job 109 is paused, certification results are 0, no strategy is `VALIDATED`, paper accounts are 0, BTRS decisions are 0, BTES orders are 0, agent contracts are 0, recovery requirements are 0, security assurance is 0, or performance assurance is 0. The row stores those counts. It does not turn a zero into a pass, and it does not call the earlier recorders.

## Certification and approval

The certification row can be written only when the gate row is `FAIL`. It stores `not_authorized`, `certified` false, and `authorizes_deployment` false. Reviewer count stays 0, so the recording operator is not treated as an independent reviewer. The rollout row can be written only when certification is `not_authorized`, and `deployed` stays false. Assurance repeats the same refusal for live trading. `BTIS_PRODUCTION_APPROVED` stays at its default and at the example value `no`.

## Rollout, abort, verification, and recertification

No stage is executed. The rollout row stores unit count 0 and stage count 0. Abort is the refusal to start. Post-deployment verification stays `unknown` because no artifact and no fresh worker sample are present. Recertification stays `unknown` because there is no certificate to expire and no vulnerability count to compare. A material change cannot invalidate a certification that was not issued. The row records that absence.

## Safeguards

`execution_enabled` stays false on every new row. BTRS remains the risk gate. Paper fills and ledger replay stay unchanged. Agents gain no tool. The writer grant on `auth.users` is recorded and not changed. New tables stay off `BtbsBase`, so revision `0005` does not create them. Evidence does not contain an endpoint or a secret. Assurance does not write `CERTIFIED` and does not authorize deployment or live trading. Job 109 stays paused. Spec 494 stays unsupported.

## Acceptance criteria

- Identity, certification, rollout, rollback, and assurance stay `not_authorized`.
- The build stays `unverified`. Configuration and compatibility stay `NOT_EVALUATED`. Gates stay `FAIL`. Verification and recertification stay `unknown`. Simulation stays `not_run`.
- `certified`, `authorizes_deployment`, and `authorizes_live` stay false. No artifact hash, reviewer, expiry, or vulnerability count is invented.
- Strategy statuses stay `RESEARCH`. Paper accounts stay 0. `execution_enabled` stays false.
- The new page section is empty until a rolled-back test writes rows. POST `/btbs` stays 405. The section does not show `BUILT`, `TECHNICALLY_READY`, `CERTIFIED`, `APPROVED`, or `DEPLOYED`.
- Committed release rows are 0 after the tests. Job 109 stays paused at cursor 9,544,050. The gap stays 5,301 blocks after 9,544,049.
- No production database is migrated, no unit is installed, no secret file is written, and no destructive test is run.

## Open questions

1. A reproducible artifact needs a lockfile and a build. Creating either one is outside Phases 02–15 unless a later approval names that change.
2. Installing systemd, writing `/etc/btis/btis.env`, or setting `BTIS_PRODUCTION_APPROVED=yes` is a deployment action. This plan does not do it.
3. Closing the block gap and the 2,904-block analytics lag is collection work. Mission 30 does not start it.
4. Binding the current git commit as a source revision would change on the next commit and would still lack a lockfile. The stored source revision stays null.
5. A numeric RPO, RTO, latency objective, or vulnerability count is not proposed. One can be stored only after a measured baseline and an explicit approval of that number.

Mission 31 is not started.
