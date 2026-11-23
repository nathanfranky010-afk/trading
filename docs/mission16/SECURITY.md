# Mission 16 security

`certify_security` in `app/backtesting/certification.py` scans `blockchain`, `paper`, `risk`, and `execution` with the Mission 10 ban list. `execution_enabled` stays false. The evidence does not contain a database URL.

Signing isolation is `PASS`. The scan is clear. Paper and execution do not import bittensor and do not call `submit_`. The same scan in `tests/test_mission10_isolation.py` passed.

The governance gate is `FAIL`. `btbs.governance_versions` is absent. `open_account` does not read an approval. `reactivate` raises `approval`. A second call returns the same rows.

`tests/test_mission16_security.py` passed and rolled the rows back. The schema head stays `0037_certification_requirements`.
