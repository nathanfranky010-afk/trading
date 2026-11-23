# Mission 40 release

The release reading is `m40-release-v1` and `not_authorized`. Frozen stays false. The lockfile stays absent. The package version stays `0.1.0`. The dependency pin stays `bittensor==11.3.0`. The commit and the migration are read when the row is recorded. This reading does not freeze a release.

The recorder is `record_closure_release`. The table is `btbs.closure_release`, revision `0330_closure_release`. `tests/test_mission40_release.py` passed and rolled the row back.
