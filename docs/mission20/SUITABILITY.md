# Mission 20 suitability

`record_suitability` in `app/backtesting/regime_intelligence.py` stores one reading at `m20-suitability-v1`. `execution_enabled` stays false.

The status is `INSUFFICIENT_DATA`. Paper accounts and journal entries are both 0. `measure` of an empty ledger leaves net P&L, drawdown, and volatility empty. Run 82 keeps its stored net of −19,248,739 rao and is not copied as a return by regime. A second call returns the same row.

`tests/test_mission20_suitability.py` passed and rolled the row back. `btis_test` is revision `0074_regime_suitability`.
