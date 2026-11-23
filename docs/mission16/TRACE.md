# Mission 16 trace

`certify_trace` in `app/backtesting/certification.py` reads the first stored buy at the analytics checkpoint, block 9,555,569, and sends it through BTRS with `r` and `d` unset. `execution_enabled` stays false. `open_account` is not called.

The signal trace is `FAIL`. BTRS rejects the buy with `missing_expiry`. The permitted size stays empty. One risk decision is written inside the test transaction. A second call returns the same rows and does not write another decision.

The governance gate is `FAIL`. `btbs.governance_versions` is absent. No paper account and no dry-run order are opened.

`tests/test_mission16_trace.py` passed and rolled the decision back. The schema head stays `0037_certification_requirements`.
