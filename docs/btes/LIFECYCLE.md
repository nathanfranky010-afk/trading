# Dry-run lifecycle

`app/execution/lifecycle.py` keeps an in-memory order log. Nothing is stored in PostgreSQL and nothing is submitted. `execution_enabled` stays false.

The order states are `CREATED`, `VALIDATING`, `VALIDATED`, `REJECTED`, `EXPIRED`, `DRY_RUN_COMPLETE`, `CANCELLED`, and `FAILED`. A new order moves `CREATED` to `VALIDATING`. From there it becomes `VALIDATED`, `REJECTED`, or `EXPIRED`. `VALIDATED` may become `DRY_RUN_COMPLETE`, `EXPIRED`, `CANCELLED`, or `FAILED`. The other four states have no onward transition. A second pass over a finished order appends no event.

`DRY_RUN_COMPLETE` is reached only when the unsigned record is complete and its SCALE bytes are empty. A record that is still missing `hotkey`, `limit_price`, or `allow_partial` stays `VALIDATED` with retry `needs_input`. A later pass with those observed values completes once. A processing time at or after `expires_at` becomes `EXPIRED` with retry `no_retry`. A policy refusal becomes `REJECTED`, and it has no intent id. A rejected secret or a negative limit price is not written into the log. The order stays `VALIDATED` and the returned reason is the refusal.

Cancel is allowed from `CREATED`, `VALIDATING`, and `VALIDATED`. Cancel of a finished order raises `illegal_transition` and leaves the log unchanged.

`halt` appends one machine event, `HALTED`. A second halt does not append another. `resume` raises `halted` and does not clear it. While halted, `advance` processes nothing. An order that was already `VALIDATED` stays there.

Restart is a replay of the event tuple. The sequence must be contiguous, and each event must be a legal transition. An order event after `HALTED` is refused. Replaying a completed log and advancing again does not add a second `DRY_RUN_COMPLETE`.

Two overlapping advances of the same decision take the machine lock. The log contains one completion.

`tests/test_btes_lifecycle.py` passed. Persistence of this log is a later phase.
