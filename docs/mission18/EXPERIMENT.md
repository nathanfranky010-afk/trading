# Mission 18 experiment

`record_experiment` in `app/backtesting/portfolio_intelligence.py` stores one row at `m18-experiment-v1`. `execution_enabled` stays false.

The state is `not_opened`. Paper accounts and journal entries are 0. No account id is stored, and cash stays empty. A second call returns the same row.

`tests/test_mission18_experiment.py` passed and rolled the row back. `btis_test` is revision `0056_portfolio_experiments`.
