# Mission 11 Phase 05 incidents

`app/monitoring/incidents.py` records causes that are already in stored rows. It does not open the chain, restart a worker, or change `execution_enabled`.

Each row has severity, evidence, a recommended action, the first observed time, and a state of open, acknowledged, resolved, or suppressed. A repeated name and evidence updates the open row instead of inserting another. Acknowledgement keeps the first observed time. Resolving allows a later occurrence to open a new row. Suppression through a later time drops further copies of that name.

The stored live checkpoint is old enough to open `checkpoint_stalled`. A dry-run checkpoint marked halted inside the test opens `emergency_halt` with the action “Leave the dry-run halt in place.” No paper account is stored, so no paper mismatch is invented. No risk violation is stored. The strategy sample has no `processing_failed` error.

`tests/test_mission11_incidents.py` passed and rolled the rows back. `btis_test` is revision `0019_operational_incidents`. Production was not migrated. The health command was not pointed at the worker database.
