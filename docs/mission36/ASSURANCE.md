# Mission 36 assurance

Operations assurance is `m36-assurance-v1` and `not_authorized`. The scope is the research database. Certified stays false. This reading does not certify operations and does not authorize live trading.

The recorder is `record_operations_assurance` in `app/backtesting/operational_validation.py`. The data, execution, portfolio, monitoring, and lifecycle recorders were not overwritten.

The table is `btbs.integration_assurance`, revision `0282_integration_assurance`. `tests/test_mission36_assurance.py` passed and rolled the row back. The page does not show this row.
