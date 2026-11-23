# Mission 20 taxonomy

`record_taxonomy` in `app/backtesting/regime_intelligence.py` stores one row at `m20-taxonomy-v1`. `execution_enabled` stays false.

The status is `not_applied`. The labels are `bullish`, `bearish`, `sideways`, `high_volatility`, and `uncertain`, which are the names allowed on `btis.market_regimes`. The first matching rule wins, so the labels are mutually exclusive. `uncertain` is the insufficient-data state. Liquidity deterioration, correlation instability, and a systemic TAO shock are not stored labels. Regime rows are 0. No label was added. A second call returns the same row.

`tests/test_mission20_taxonomy.py` passed and rolled the row back. `btis_test` is revision `0070_regime_taxonomies`.
