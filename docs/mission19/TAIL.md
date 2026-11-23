# Mission 19 tail risk

`record_tail` in `app/backtesting/stress_intelligence.py` stores one reading at `m19-tail-v1`. `execution_enabled` stays false.

The status is `NOT_EVALUATED`. The paper journal has 0 entries, so the loss sample has 0 observations. VaR and Expected Shortfall stay empty. No confidence level and no horizon are stored. The evidence states that VaR is not a maximum loss. Run 82 keeps its stored net of −19,248,739 rao and is not copied. A second call returns the same row.

`tests/test_mission19_tail.py` passed and rolled the row back. `btis_test` is revision `0059_tail_risk_estimates`.
