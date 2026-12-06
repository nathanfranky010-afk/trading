# Strategy publisher inputs, btss-publish-v5

`execution_enabled` stays false. The regime rule is unchanged. Migration `0357_regime_map_note` adds a nullable `regime_map_note` on `btss.strategy_signals`. Existing rows stay null. The migration refuses a database named `btis`.

## Why live mean reversion stayed blocked

`app/analytics/correlation.py` `classify` writes `uncertain` in more than one case:

- `ambiguous_trend`: the t-stat was computed, coverage was enough, the spot was not stale, volatility was not high, and the absolute t-stat sat between `t_flat` (1) and `t_trend` (2). That is low directional movement that the sideways rule did not claim.
- `stale_spot`, `inactive_price`, and a coverage reason such as `insufficient_history`: the measurement is missing. Those stay blocked.

The PR #36 map only rewrote the stored label `sideways`. Live rows are `uncertain` with reason `ambiguous_trend`, so that map never ran, and the regime rule read `uncertain` as `unknown`.

## What the publisher does when the map is on

`BTIS_REGIME_MAP_ENABLED=true` still rewrites `sideways` to `range_bound`. It also rewrites `uncertain` to `sideways`, and then to `range_bound`, when all of these are stored on the regime row:

- evidence reason `ambiguous_trend`
- a t-stat is present
- absolute t-stat is below `BTIS_REGIME_UNCERTAIN_MAX_ABS_T` (default `2`)
- volatility label is not `high`

A missing reason, a missing t-stat, `stale_spot`, `inactive_price`, or thin history stays `uncertain`. Bullish and bearish are not rewritten. The map off leaves every label alone.

The latest bar's note is stored on the signal as `regime_map_note`, for example `ambiguous_trend:t=1.4` or `not_mapped:stale_spot`.

## Deploy

Upgrade the test database to `0357_regime_map_note`. Restart only the strategies worker (`python -m app.workers.strategies --follow`). Collector, analytics, paper, and the research app stay up. Analytics does not need a restart: it already stores the reason and the t-stat.
