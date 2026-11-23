# Mission 40 reconciliation

Reconciliation is `m40-reconciliation-v1` and `FAIL`. Platform decision rows and requirement rows stay 0. No committed release decision is stored. The Mission 39 recorder was not called.

The recorder is `record_closure_reconciliation` in `app/backtesting/project_closure.py`. The table is `btbs.closure_reconciliation`, revision `0323_closure_reconciliation`. `tests/test_mission40_reconciliation.py` passed and rolled the row back.
