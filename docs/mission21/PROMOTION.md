Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 promotion

`record_promotion` in `app/backtesting/research_orchestration.py` stores one reading at `m21-promotion-v1`. `execution_enabled` stays false.

The state is `refused`. `btbs.governance_versions` is absent. `reactivate` raises `approval`. The Mission 16 sequence is recomputed and the decision stays `FAIL`, including `governance_gate FAIL` and `live execution is not authorized`. No previously stored certification state is changed. Approving risk decisions stay 0. No strategy is activated, and none becomes `VALIDATED`. A second call returns the same row.

`tests/test_mission21_promotion.py` passed and rolled the rows back. `btis_test` is revision `0091_research_promotions`.
