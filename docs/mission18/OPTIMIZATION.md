# Mission 18 optimization

`record_optimization` in `app/backtesting/portfolio_intelligence.py` stores six rows at `m18-optimization-v1`. `execution_enabled` stays false.

The methods are equal weight, risk budget, volatility-adjusted, mean-variance, robust covariance, and liquidity-constrained. Each status is `unavailable`. Portfolio books are 0, so equal weight is not applied. The holdout is not scored. Risk aversion stays empty. No solver is called. A second call returns the same six rows.

`tests/test_mission18_optimization.py` passed and rolled the rows back. `btis_test` is revision `0050_portfolio_optimizations`.
