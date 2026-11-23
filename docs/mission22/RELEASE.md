# Mission 22 release

`record_release` in `app/backtesting/paper_release.py` stores one request at `m22-release-v1`. `execution_enabled` stays false.

The state is `REJECTED`. Twelve strategy versions are stored, and every code hash is `0`, so the code hash is unverifiable and the source revision stays empty. No package is built. Research campaigns are 0. `btbs.governance_versions` is absent. Virtual capital and exposure stay empty. No paper account is opened. The fingerprint is the sha256 of that refusal. A second call returns the same row.

`tests/test_mission22_release.py` passed and rolled the row back. `btis_test` is revision `0093_paper_releases`.
