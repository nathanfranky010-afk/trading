Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 reproducibility

`record_reproduction` in `app/backtesting/research_orchestration.py` stores one reading at `m21-reproduction-v1`. `execution_enabled` stays false.

The state is `not_reproduced`. Twelve strategy versions are stored, and every code hash is `0`, so the code hash is unverifiable. No replay was run. No source revision is stored. A second call returns the same row. The stored hashes are unchanged.

`tests/test_mission21_reproduction.py` passed and rolled the row back. `btis_test` is revision `0090_research_reproductions`.
