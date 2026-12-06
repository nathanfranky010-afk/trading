# Strategy publisher inputs, btss-publish-v4

Rules and thresholds are unchanged. `execution_enabled` stays false. Migration `0355_rotation_measurements` adds `btis.rotation_measurements`. Migration `0356_signal_target` adds `btss.strategy_signals.target_strategy` and includes it in the idempotency key. Existing signal rows are kept. A null target stays unique with the old columns. Both migrations refuse a database named `btis`.

## Regime targets

The regime rule is evaluated once per name in its allowed map. Each result is its own signal, and `decision_id` includes `target_strategy`. The unique key is version, lifecycle, block, input version, and target. A second target no longer rolls the publish transaction back.

`BTIS_REGIME_MAP_ENABLED=true` rewrites `sideways` to `range_bound` on `context.regime` and on `regime_history` before the rule runs. The rule still starts from `unknown` and adopts a label only after it appears on two blocks (`persist` is 2). A stored `uncertain` label is still `unknown` inside the rule. The publisher does not change that.

## Paper repeat buy

The paper request sets `lifecycle_already_open` and `open_positions` from the latest `paper_snapshots` row whose block is at or before the signal. A later snapshot is ignored. No snapshot is an empty book.

`paper.risk` defaults to `btrs-paper-policy-v1`, `max_open_positions` 3, and `allow_scale_in` false. A BUY for a lifecycle that book already holds is `position_limit`. The same reason is stored on the risk decision, the violation row, and the paper order. Set `BTIS_PAPER_ALLOW_SCALE_IN=true` to allow adding to a held lifecycle while the open count is still under the cap. `BTIS_PAPER_MAX_OPEN_POSITIONS` changes the cap. A `Policy()` built without those fields still leaves the cap unset.

## Rotation

For the reference size (`strategy_publisher.reference_size_tao`, default 1 TAO):

- Entry cost is the stored buy quote's `slippage_rao` at that size, latest block at or before the pin, not stale. The fee is not added.
- Exit cost is the stored sell quote's `slippage_rao` whose size is that buy's `output_rao`.
- Advantage is `floor(score / 100 * reference size)` in rao. The score is `btas-score-pctrank-v1`. A missing score stays missing. A stored 0 stays 0.
- Risk penalty is that buy quote's stored `price_impact`. It is not recomputed when the column is NULL.

A missing quote, slippage, score, or impact stays NULL. The first row for a lifecycle and block is kept.

Rotation can leave `missing:universe` when every eligible lifecycle has all seven fields. It still skips a name whose advantage is not greater than entry cost plus exit cost. That comparison is the existing rule.

## Relative value

`strategy_publisher.relative_pairs` lists lifecycle ids. The signal is built on the first id. Training is the older `training_bars` shared 5-minute closes. Eval is the next `eval_bars`. A bucket that has not finished is excluded. A missing close stays missing. `short_available` is false.

`derive_pairs` defaults to false. When true, the publisher adds stored Pearson pairs (`alpha_tao`, `24h`) at or before the pin whose absolute coefficient is at least `pair_min_correlation` and whose observation count is at least `pair_min_observations`.

An extreme residual still returns `short_unavailable`. A passing residual still returns `missing:cost` because scenario entry, exit, and advantage are not stored.

## Fusion technical

Analytics already stores Wilder RSI on `technical_indicators` (`btas-indicators-v1`, length 14, 5-minute). That value is 0–100, which is the fusion scale. The publisher reads the latest row at or before the pin. A missing row, or a value outside 0–100, stays missing. No second RSI is computed.

## Deploy

Upgrade the test database to `0356_signal_target`. Restart the strategies worker (`python -m app.workers.strategies --follow`) and the paper worker (`python -m app.workers.paper --follow`). Collector, analytics, and the research app stay up. The strategies worker must restart after `0356`, or the regime pass keeps failing the old unique key.
