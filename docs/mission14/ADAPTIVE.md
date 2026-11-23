# Mission 14 adaptive risk

`apply` in `app/backtesting/adaptive.py` runs after the data-quality reading. The rule version is `m14-adaptive-v1`. A repeat returns the stored row. `execution_enabled` stays false.

The action is `block`. The policy is the default `Policy()`, so `r` and `d` stay unset. The stored buy at block 9,555,569 has no expiry, so BTRS rejects it with `missing_expiry` and permits no rao. A separate in-memory buy that reaches the budget line is rejected with `risk_budget_not_configured`. That probe is not stored. No paper account or fill is written.

The test rolled the row back. `btis_test` is revision `0035_monitoring_actions`.
