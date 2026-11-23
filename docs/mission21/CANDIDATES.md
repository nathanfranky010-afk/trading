# Mission 21 candidates

`record_candidate` in `app/backtesting/research_orchestration.py` stores one reading at `m21-candidate-v1`. `execution_enabled` stays false.

The state is `ineligible`. Accepted research datasets are 0, regime rows are 0, and the paper journal is empty. Out-of-sample P&L, drawdown, costs, liquidity, turnover, and regime robustness stay empty. No confidence is stored. A second call returns the same row.

`tests/test_mission21_candidate.py` passed and rolled the row back. `btis_test` is revision `0088_research_candidates`.
