# Mission 31 assurance

Data assurance is `m31-assurance-v1` and `not_authorized`. The scope is the research database. Certified stays false. This reading does not certify the dataset and does not authorize live trading.

The recorder is `record_data_assurance` in `app/backtesting/historical_integrity.py`. `app/backtesting/quality.py` remains the Mission 14 observer.

The table is `btbs.data_assurance`, revision `0215_data_assurance`. `tests/test_mission31_assurance.py` passed and rolled the row back. The page does not show this row.
