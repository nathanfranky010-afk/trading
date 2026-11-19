# Deployment

Nothing new is installed. Existing unit files under `deployment/systemd/` and `BTIS/deployment/systemd/` are repository files. They are not enabled here.

`btis-analytics` still exits after the config check because `schedule_seconds` is null. A BTSS schedule is not added in Phase 01.

The live collector is not running. The working tree does not contain the collector modules that `HEAD` has under `BTIS/app/collectors/`. Starting `btis-live` from the root package does not resume the Finney soak.

Production schema `btis` is Alembic `0001_initial_schema`. Applying `0002` or `0003`, or creating schema `btss`, waits for an explicit migration request.

No backup script was run. No OS user was created.
