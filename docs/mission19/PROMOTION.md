# Mission 19 promotion

`record_promotion` in `app/backtesting/stress_intelligence.py` stores one request at `m19-promotion-v1`. `execution_enabled` stays false.

The state is `refused`. `btbs.governance_versions` is absent. `reactivate` raises approval. No estimated loss is stored. A lower estimated loss is not a reason to activate. Strategy statuses stay `RESEARCH`. A second call returns the same row.

`tests/test_mission19_promotion.py` passed and rolled the row back. `btis_test` is revision `0068_stress_promotions`.
