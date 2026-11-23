# Mission 14 performance

`evaluate` in `app/backtesting/performance.py` reads each frozen baseline for an accepted dataset. The rule version is `m14-performance-v1`. A repeat returns the stored rows. `execution_enabled` stays false.

The paper journal has no entries, and each baseline recorded that count. `measure` is called with an empty equity path and `describe` is called with no closed trades. The status is `INSUFFICIENT_DATA`. Net P&L, realized P&L, unrealized P&L, maximum drawdown, volatility, Sharpe, Sortino, fees, and turnover stay empty. A supplied risk-free rate is refused. The note is the reshuffle note, and it does not predict a later return.

The test rolled the rows back. `btis_test` is revision `0032_monitoring_evaluations`.
