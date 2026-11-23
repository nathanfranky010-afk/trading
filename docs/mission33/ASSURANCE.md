# Mission 33 assurance

Portfolio assurance is `m33-assurance-v1` and `not_authorized`. The scope is the research database. Certified stays false. The portfolio is not activated. This reading does not certify a portfolio and does not authorize live trading.

The recorder is `record_allocation_assurance` in `app/backtesting/portfolio_construction.py`. `app/backtesting/portfolio.py` and `portfolio_intelligence.py` were not overwritten.

The table is `btbs.construction_assurance`, revision `0241_construction_assurance`. `tests/test_mission33_assurance.py` passed and rolled the row back. The page does not show this row.
