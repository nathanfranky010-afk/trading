# Mission 16 mathematics

`certify_math` in `app/backtesting/certification.py` writes two rows at `m16-math-v1`. `execution_enabled` stays false. `result_is_performance` stays false.

The six stored quotes each have a pool fee rate. Each stored fee equals `size_rao * fee_rate // 65535`. The fee reading is `PASS`, with 6 checked, 6 matched, and 0 unevaluated. A quote with no stored fee rate would stay unevaluated. No price-impact formula was applied. Run 82’s −19,248,739 rao is not copied.

The paper journal has 0 entries. `measure(())` leaves net P&L, drawdown, volatility, Sharpe, Sortino, fees, and turnover empty. `describe(())` reports 0 closed trades. That empty-ledger reading is `PASS`. A non-empty journal is refused. A second call returns the same rows.

`tests/test_mission16_math.py` passed and rolled the rows back. The schema head stays `0037_certification_requirements`.
