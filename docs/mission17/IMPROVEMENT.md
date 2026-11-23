# Mission 17 research record

`record_improvement` in `app/backtesting/improvement.py` stores one blocked record at `m17-research-v1`. `execution_enabled` stays false.

Accepted datasets, stored test P&L rows, fee rates, and approving risk decisions are all 0. No test P&L is stored. The holdout was not searched. `cross_subnet` stays false. No research dataset or approval was created. A second call returns the same row.

`tests/test_mission17_improvement.py` passed and rolled the row back. `btis_test` is revision `0041_research_improvements`.
