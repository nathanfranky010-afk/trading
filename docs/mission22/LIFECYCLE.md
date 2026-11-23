# Mission 22 lifecycle

`record_lifecycle` in `app/backtesting/paper_release.py` stores one reading at `m22-lifecycle-v1`. `execution_enabled` stays false.

The state is `REJECTED`. The release request stays rejected. `DRAFT`, `PACKAGED`, `VERIFIED`, `APPROVED`, `SHADOW`, `CANARY`, `ACTIVE_PAPER`, `SUSPENDED`, `ROLLED_BACK`, `REVOKED`, and `EXPIRED` are not written. Job 109 stays `paused` at cursor 9,543,714. A second call returns the same row.

`tests/test_mission22_lifecycle.py` passed and rolled the rows back. `btis_test` is revision `0102_paper_release_lifecycles`.
