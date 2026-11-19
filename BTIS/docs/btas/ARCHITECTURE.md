# BTAS architecture

BTAS is another writer and a set of read models on the existing BTIS processes. It does not open a second chain client for collection, and it does not create a second database.

```text
btis-live / btis-backfill
        │  raw blocks, events, pool snapshots, prices
        ▼
btis-analytics          existing app/processing libraries
        │  trades, candles, flows, whales, features
        ▼
btas-analysis           new calculations, same database
        │  overviews, correlations, regimes, scores, alerts
        ▼
btis-api                existing FastAPI app, reader role, 127.0.0.1
        ▼
dashboard               later phase, localhost only
```

`btis-live` keeps the only steady chain subscription. Quote calls for liquidity estimates are scheduled analytics reads through the existing `MarketStateReader`, at stored heights, and they are not added to the per-block collector. Analytics CPU stays on the existing backfill and analytics budget (`Nice=10`, `CPUQuota=50%` in the unit files) so ingestion is not starved. That split is already the BTIS process model. It has not been measured under a real analytics workload, because `btis-analytics` currently returns after the config check.

## Where code goes

| Concern | Reuse | Add later |
| --- | --- | --- |
| Chain reads | `app/blockchain` | No new RPC names |
| Raw collection | `app/collectors` | Spot-price fill is a BTIS repair, not a second collector |
| Trades, candles, flows, whales, anomalies, features | `app/processing` | Call these functions. Do not reimplement `stake-event-spec491-v1` or `capital-flow-spec491-v1` |
| Empty packages | `app/analytics/indicators`, `capital_flows`, `whale_tracking`, `anomalies` | BTAS implementations land here when a phase is approved |
| Research rows that BTIS does not already store | new tables in schema `btis` | See `DATA_CONTRACTS.md` |
| HTTP | `app/api/service.py` | New GET routes, same error document, reader role |
| Config | `app/config` and `config/base.yaml` | BTAS weights, windows, quote sizes, cooldowns |
| Logs | `app/core/logging.py` and `redact` | No new secret channel |
| Worker | `app/workers/analytics.py` | Grow this command. A second process is unnecessary |

Package `app/features` and `app/database/repositories` are empty. BTAS uses `app/processing/features.py` for the feature view that already exists. Repositories are added only when a query is shared by the worker and the API.

## Checkpoints

Ingestion keeps stream `live_blocks`. Analysis uses its own checkpoint stream, for example `btas_analysis`, storing the last block whose derived rows are complete. A crash retries that block. It does not move the ingestion checkpoint. Re-running a block is an update of the same primary key, not a second score.

## Scheduling proposal

Refresh from finalized data only. The first useful schedule, after repairs, is a 5-minute analytics pass over closed buckets, with concurrency 1. Per-block scoring of all modules is not proposed. Windows of 1h and longer stay disabled while coverage is shorter than the window. External notification is off.

## Dashboard proposal

There is no frontend in the repository. The recommended Phase 10 UI is server-rendered HTML inside the existing FastAPI app, bound to `127.0.0.1`, reading the same services as the JSON API. That avoids a second runtime. A separate Vite or Node client is the alternative and needs an explicit choice before Phase 10.

## What Phase 01 does not add

No package, migration, route, or worker behavior. The diagram is the contract for later approved phases.
