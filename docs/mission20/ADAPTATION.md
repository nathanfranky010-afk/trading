# Mission 20 adaptation

`record_adaptation` in `app/backtesting/regime_intelligence.py` stores one request at `m20-adaptation-v1`. `execution_enabled` stays false.

The state is `refused`. `btbs.governance_versions` is absent. `reactivate` raises approval. Exposure stays empty and is not increased. No strategy is activated. Strategy statuses stay `RESEARCH`. A second call returns the same row.

`tests/test_mission20_adaptation.py` passed and rolled the row back. `btis_test` is revision `0076_regime_adaptations`.
