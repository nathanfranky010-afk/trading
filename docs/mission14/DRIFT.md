# Mission 14 drift

`detect` in `app/backtesting/drift.py` stores one reading per evaluation. The rule version is `m14-drift-v1`. A repeat returns the stored row. `execution_enabled` stays false. The function does not call BTRS.

Each evaluation has zero closed trades, which is below the floor of 2. The status is `INSUFFICIENT_DATA`. The reason says a stored loss is not drift. Run 82's P&L is not written into the reason. Rolling comparison, drawdown, cost-adjusted underperformance, bootstrap, and trade-distribution checks stay `INSUFFICIENT_DATA` for the same sample. CUSUM stays `unavailable` because no CUSUM formula is documented. `risk_decision_id` stays empty, and no risk decision is inserted.

The test rolled the rows back. `btis_test` is revision `0033_monitoring_drift`.
