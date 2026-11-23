# Mission 20 certification

`record_certification` in `app/backtesting/regime_intelligence.py` stores one reading at `m20-certification-v1`. `execution_enabled` stays false.

The state is `FAIL`. The Mission 16 release decision is recomputed and stays `controlled paper trading FAIL`, including `governance_gate FAIL`. `btbs.governance_versions` is absent. Live execution is not authorized. No previously stored requirement state is changed. A second call returns the same row.

`tests/test_mission20_certification.py` passed and rolled the certification rows back. `btis_test` is revision `0080_regime_certifications`.
