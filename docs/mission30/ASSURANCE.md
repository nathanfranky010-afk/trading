# Mission 30 assurance

Release assurance is `m30-assurance-v1` and `not_authorized`. The scope is the research database. Certified stays false. Deployment stays unauthorized. This reading does not authorize live trading.

The recorder is `record_release_assurance` in `app/backtesting/release_engineering.py`. `app/backtesting/paper_release.py` remains the Mission 22 paper release.

The table is `btbs.release_assurance`, revision `0202_release_assurance`. `tests/test_mission30_assurance.py` passed and rolled the row back. The page does not show this row.
