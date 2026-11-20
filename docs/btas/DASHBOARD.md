# Dashboard

No frontend exists in this repository. Phase 01 does not add one.

## Proposal

Phase 10 renders pages from the existing FastAPI process, on `127.0.0.1` only, using the reader role. The pages call the same query functions as the JSON API. A Node toolchain is not required for that choice. A separate browser client remains possible if you reject the server-rendered option before Phase 10.

## Pages

- Global overview for one window, with coverage and the UTC bucket
- Sortable subnet ranking, root excluded, exclusions listed
- Spot candles and execution candles as two series
- Executed volume
- Capital-flow heatmap of lifecycles by bucket
- Whale events with the threshold
- Liquidity quotes and the size they used
- Correlation matrix
- Regime label and the evidence JSON
- Anomalies, labeled “Research signals. Not trading instructions.” as the API already requires
- Historical scores for one lifecycle

## Required states

Every page shows the as-of block, the data time in UTC, units, and whether the figure is observed or withheld. Empty and error states use the API error document. Filters are window, lifecycle, and a minimum TAO reserve. There is no button that submits a transaction, and no secret in the page.

## Section states

| State | Shown as |
| --- | --- |
| Data available | Table |
| No matching records | `No rows for covered dataset <stream>.` The checkpoint exists |
| Data not yet collected | Page 503 `not_ready` with the pass table. Per section, `coverage_gap` when no pass has stored the stream |
| Insufficient history | `insufficient_history` with the missing amount, from the last pass |
| Unsupported runtime | `unsupported_runtime` naming the block and spec |
| Processing failure | `processing_failed` with the exception text |
| No approved method | `method_not_configured` for scores, regimes, correlations, and liquidity |

The "Pass status" table lists each stream, its checkpoint block, and its last recorded state. Lifecycle is a drop-down of open lifecycles. An empty value means all lifecycles. A non-integer is 400. An unknown id is 404.
