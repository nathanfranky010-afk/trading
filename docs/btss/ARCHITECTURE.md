# BTSS architecture

Proposed. Not implemented.

```text
BTIS warehouse
    → read-only adapter
    → feature snapshot at one lifecycle and one available_at
    → eligibility filter
    → strategy registry
    → strategy.evaluate(context)
    → regime filter
    → signal fusion
    → signal lifecycle
    → schema btss
    → read-only API and dashboard
```

BTBS later calls the same `evaluate` function with a simulated clock and a synthetic portfolio. It does not get a second copy of the rules.

## Boundaries

| Piece | Responsibility |
| --- | --- |
| `app/blockchain` | The only future importer of `bittensor`. Read-only. BTSS does not add a second client |
| `app/collectors` and `app/workers/live.py` | Ingestion. BTSS does not subscribe to the chain |
| `app/analytics` | BTAS calculations, when those modules exist. BTSS reads their rows |
| `app/btss` | Strategies, eligibility, fusion, and signal persistence. Proposed package name so the rules are not copied into `app/analytics` |
| API | Existing FastAPI app, reader role, `127.0.0.1`. No write route and no execution control |

Evaluation receives a `StrategyContext`. It returns a `StrategyDecision`. The engine persists that decision. A strategy module does not import SQLAlchemy or the chain SDK.

## Clock and identity

`available_at` is the time the input was allowed to be used. Event time can be earlier. A row with `available_at` after the evaluation instant is invisible. The durable market key is `subnet_lifecycle_id`, together with network and block height. Netuid is a display field.

## Portfolio

If no position snapshot is supplied, the decision is conditional: BUY and HOLD may be emitted as intentions, and SELL is an exit intention rather than a short. The engine must not invent a holding.

## Failure isolation

One strategy exception is stored on that strategy run. Other strategies in the same pass still finish. Registry status `DISABLED` produces no new signal. Status `VALIDATED` is not set by this system.

## What is not built

There is no scheduler, lock, outbox, or dashboard for BTSS. `btis-analytics` does not call strategy code.
