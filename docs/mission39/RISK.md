# Mission 39 risk

Risk acceptance is `m39-risk-v1` and `FAIL`. Risk policies, risk decisions, approvals, paper accounts, and execution orders stay 0. `approval_checked` stays false. Opening an account still does not consult a research approval. The account function was not wrapped.

The recorder is `record_platform_risk`. The table is `btbs.platform_risk`, revision `0314_platform_risk`. `tests/test_mission39_risk.py` passed and rolled the row back.
