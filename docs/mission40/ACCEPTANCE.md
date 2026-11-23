# Mission 40 acceptance

The closure decision is `m40-decision-v1` and `REJECTED`. `closes_project` stays false. Certified stays false. `authorizes_live` stays false. Reviewer count stays 0. Scope is the research database. This reading rejects project closure and does not authorize live trading.

The decision is `DEFERRED` only when the measured gap is gone, opening an account consults a research approval, and a committed release-candidate row is present. This version has no path that stores `ACCEPTED` or closes the project.

The recorder is `record_closure_decision` in `app/backtesting/project_closure.py`. `app/backtesting/platform_acceptance.py` and `app/paper/account.py` were not overwritten. `record_platform_decision` was not called.

The table is `btbs.closure_decisions`, revision `0335_closure_decision`. `tests/test_mission40_decision.py` passed and rolled the row back. The page shows `REJECTED` after that row is stored. Platform decision rows stay 0.
