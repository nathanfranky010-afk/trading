# Mission 40 risk

Risk handover is `m40-risk-v1` and `FAIL`. Risk policies, risk decisions, approvals, paper accounts, and execution orders stay 0. `approval_checked` stays false. Opening an account still does not consult a research approval. The account function was not wrapped.

The recorder is `record_closure_risk`. The table is `btbs.closure_risk`, revision `0326_closure_risk`. `tests/test_mission40_risk.py` passed and rolled the row back.
