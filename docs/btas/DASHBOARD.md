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

## Blocked today

The warehouse cannot fill these pages. The honest Phase 10 starting point, if implementation were approved against the current database, is the empty and coverage-gap states.
