# Mission 13 candidates

`record` in `app/backtesting/candidates.py` stores one row per hypothesis bound to an accepted dataset. The rule version is `m13-candidate-v1`. A repeat returns the stored row. `execution_enabled` stays false.

A ready hypothesis is passed to Mission 12 `review`. The candidate copies those eight checks. `hold_tao`, `buy_and_hold`, and `momentum` pass the stored-window, config-hash, and checksum checks. Each is `rejected` because no test P&L, fee rate, approving risk decision, stable fold pair, or per-subnet result is stored. The stored return on run 82 is not read, and `ranked_by_return` stays false.

`mean_reversion` stays blocked with `regimes_absent`. No review row is written for it. The candidate reason is that text.

A candidate is `selected` only when the review state is `approved`, execution stays disabled, and the stored assumption begins with `runtime-quote-v1`. None of the four current hypotheses meet that. `record` does not call `promote`. No paper account and no dry-run order are written. The test rolled the rows back. `btis_test` is revision `0024_strategy_candidates`.
