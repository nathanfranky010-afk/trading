# Mission 19 drawdown

`record_drawdown` in `app/backtesting/stress_intelligence.py` stores one reading at `m19-drawdown-v1`. `execution_enabled` stays false.

The status is `INSUFFICIENT_DATA`. Paper accounts and journal entries are both 0. `measure` of an empty ledger leaves net P&L, drawdown, and volatility empty. No high-water mark is stored. Run 82 keeps its stored net of −19,248,739 rao and is not copied. A second call returns the same row.

`tests/test_mission19_drawdown.py` passed and rolled the row back. `btis_test` is revision `0063_stress_drawdowns`.
