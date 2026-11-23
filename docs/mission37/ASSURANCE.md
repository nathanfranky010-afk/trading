# Mission 37 assurance

Reliability assurance is `m37-assurance-v1` and `not_authorized`. The scope is the research database. Certified stays false. This reading does not certify operations and does not authorize live trading.

The recorder is `record_reliability_assurance` in `app/backtesting/service_reliability.py`. `app/monitoring/health.py`, `disaster.py`, and `performance_engineering.py` were not overwritten.

The table is `btbs.reliability_assurance`, revision `0295_reliability_assurance`. `tests/test_mission37_assurance.py` passed and rolled the row back. The page does not show this row.
