# Signal lifecycle

Proposed states: `CREATED`, `ACTIVE`, `EXPIRED`, `INVALIDATED`, `SUPERSEDED`.

Actions: `BUY`, `HOLD`, `REDUCE`, `SELL`, `NO_SIGNAL`, `BLOCKED`.

A new evaluation does not edit a stored signal. It appends a history row. The same idempotency key returns the original signal. Restart restores this book's watermark. A block at or before that watermark does not create a signal. This book does not write `strategy_checkpoints`.

`app/strategy/lifecycle.py` appends history and leaves the original signal state at `CREATED`. The current state is the last history row. Exit reasons are trend reversal, strategy invalidation, time stop, target, or an adverse price threshold.

Clock expiry uses the injected clock. A signal whose `expires_at` is at or before that clock becomes `EXPIRED`. The book does not read the wall clock. A repeated idempotency key returns the original history. A block at or before the watermark does not create a new signal. A new open signal supersedes the previous open signal for that strategy and lifecycle. A sell with no observed long stays `SELL` and adds `exit_without_position`. `execution_enabled` stays false.

SELL with an empty portfolio snapshot is stored as an exit intention and does not imply a short. `execution_enabled` is false on every row.

No notification is sent. Duplicate delivery is out of scope until an external channel is approved. It is not approved.

Outcomes are a separate table. They are written only after the horizon has closed. They are not inputs to the decision that created the signal.

`app/strategy/monitoring.py` averages only closed returns. A pending return is NULL and is left out of the mean, so it is not a loss and not zero. A net return is included only when a quote is present. Actual fills, portfolio return, and an uncertainty interval stay NULL. A revision appends a new outcome version and leaves the prior row unchanged. The report does not write `strategy_performance`.
