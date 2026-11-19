# Signal lifecycle

Proposed states: `CREATED`, `ACTIVE`, `EXPIRED`, `INVALIDATED`, `SUPERSEDED`.

Actions: `BUY`, `HOLD`, `REDUCE`, `SELL`, `NO_SIGNAL`, `BLOCKED`.

A new evaluation does not edit a stored signal. It appends a history row. The same idempotency key returns the original signal. Restart reads `strategy_checkpoints` and continues after the watermark.

Exit reasons, once implemented, are trend reversal, strategy invalidation, time stop, target, or an adverse price threshold. Each is a reason string on the history row.

Clock expiry uses the injected clock. A signal whose `expires_at` is at or before that clock becomes `EXPIRED`. The evaluation function itself does not read the wall clock.

SELL with an empty portfolio snapshot is stored as an exit intention and does not imply a short. `execution_enabled` is false on every row.

No notification is sent. Duplicate delivery is out of scope until an external channel is approved. It is not approved.

Outcomes are a separate table. They are written only after the horizon has closed. They are not inputs to the decision that created the signal.
