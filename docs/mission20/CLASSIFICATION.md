# Mission 20 classification

`record_classification` in `app/backtesting/regime_intelligence.py` stores one reading at `m20-classification-v1`. `execution_enabled` stays false.

The status is `not_applied`. The baseline name is `btas-regime-v2`. Regime rows are 0. Confidence stays empty. Clustering and a hidden Markov model stay unspecified. A second call returns the same row.

`tests/test_mission20_classification.py` passed and rolled the row back. `btis_test` is revision `0071_regime_classifications`.
