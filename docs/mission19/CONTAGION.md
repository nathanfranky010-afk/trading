# Mission 19 contagion

`record_contagion` in `app/backtesting/stress_intelligence.py` stores one reading at `m19-contagion-v1`. `execution_enabled` stays false.

The status is `unavailable`. `btis.subnet_correlations` has 0 rows. Tail dependence stays empty. The evidence states that a correlation is not a cause. A second call returns the same row.

`tests/test_mission19_contagion.py` passed and rolled the row back. `btis_test` is revision `0062_contagion_readings`.
