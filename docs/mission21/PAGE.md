Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 page

`/btbs` has a read-only Research orchestration section. `execution_enabled` stays false.

An empty store says “No stored research campaign.” A stored section shows `not_authorized`, `not_registered`, `not_scheduled`, `not_budgeted`, `not_run`, `not_evaluated`, `not_prioritized`, `ineligible`, `not_compared`, `not_reproduced`, `refused`, and `NOT_EVALUATED`. POST `/btbs` stays 405. The research server was restarted so the section loads.

`tests/test_mission21_page.py` passed and rolled the rows back. `btis_test` is revision `0092_research_recoveries`.
