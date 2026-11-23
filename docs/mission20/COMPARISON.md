# Mission 20 comparison

`record_comparison` in `app/backtesting/regime_intelligence.py` stores one reading at `m20-comparison-v1`. `execution_enabled` stays false.

The state is `not_compared`. Paper accounts are 0. No challenger is promoted. No paper account is opened. Posted P&L stays empty. The account count is unchanged after the write. A second call returns the same row.

`tests/test_mission20_comparison.py` passed and rolled the row back. `btis_test` is revision `0078_regime_comparisons`.
