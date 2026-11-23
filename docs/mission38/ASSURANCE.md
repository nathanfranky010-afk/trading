# Mission 38 assurance

Security assurance is `m38-assurance-v1` and `not_authorized`. The scope is the research database. Certified stays false. This reading does not certify security and does not authorize live trading.

The recorder is `record_acceptance_assurance` in `app/backtesting/security_acceptance.py`. `app/backtesting/zero_trust.py` and `app/paper/account.py` were not overwritten.

The table is `btbs.acceptance_assurance`, revision `0309_acceptance_assurance`. `tests/test_mission38_assurance.py` passed and rolled the row back. The page does not show this row.
