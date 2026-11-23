# Mission 39 candidate

The release candidate is `m39-candidate-v1` and `not_authorized`. Frozen stays false. The lockfile stays absent. The dependency pin stays `bittensor==11.3.0`. The commit and the migration are read when the row is recorded. This reading does not freeze a candidate.

The recorder is `record_platform_candidate`. The table is `btbs.platform_candidates`, revision `0311_platform_candidate`. `tests/test_mission39_candidate.py` passed and rolled the row back.
