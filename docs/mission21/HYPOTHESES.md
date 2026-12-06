Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 hypotheses

`record_hypotheses` in `app/backtesting/research_orchestration.py` stores one reading at `m21-hypothesis-v1`. `execution_enabled` stays false.

The state is `not_registered`. The four existing template names are `hold_tao,buy_and_hold,momentum,mean_reversion`. Stored hypothesis rows are 0, so none of those templates are bound and none are generated. Duplicate rows are 0. Research approvals are 0. A duplicate count is not a trading approval. No strategy is `VALIDATED`. A second call returns the same row.

`tests/test_mission21_hypothesis.py` passed and rolled the row back. `btis_test` is revision `0082_research_hypotheses`.
