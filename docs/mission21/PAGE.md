# Mission 21 page

`/btbs` has a read-only Research orchestration section. `execution_enabled` stays false.

An empty store says “No stored research campaign.” A stored section shows `not_authorized`, `not_registered`, `not_scheduled`, `not_budgeted`, `not_run`, `not_evaluated`, `not_prioritized`, `ineligible`, `not_compared`, `not_reproduced`, `refused`, and `NOT_EVALUATED`. POST `/btbs` stays 405. The research server was restarted so the section loads.

`tests/test_mission21_page.py` passed and rolled the rows back. `btis_test` is revision `0092_research_recoveries`.
