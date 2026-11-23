# Mission 14 lifecycle

`place` in `app/backtesting/lifecycle.py` stores `CANDIDATE` for each bound hypothesis after the block action. The rule version is `m14-lifecycle-v1`. A repeat returns the stored event. `execution_enabled` stays false. `btss.strategies` stays `RESEARCH`. No row is `VALIDATED` or `PAPER_ACTIVE`.

`suspend` appends `SUSPENDED` for `momentum`. A second call returns that event. `reactivate` raises `approval`. `open_position` on the suspended name raises `suspended` and writes no paper account and no dry-run order.

The test rolled the events back. `btis_test` is revision `0036_monitoring_lifecycles`.
