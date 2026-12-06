Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 21 acceptance

Twenty-seven tests passed on 2026-11-23 and rolled their rows back. `execution_enabled` stays false. The chain was not signed. Production was not migrated. Job 109 was not restarted.

The run was the thirteen Mission 21 tests, the eleven Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` were not run.

After the rollback, `btis_test` is revision `0092_research_recoveries`. Research campaigns, hypothesis registries, workflows, budgets, experiments, statistics, priorities, candidates, champions, reproductions, promotions, recoveries, research datasets, hypotheses, and certification results are 0. Paper accounts and dry-run orders are 0. No signal has execution enabled, and no strategy is `VALIDATED`. The chain still has one gap of 5,637 blocks after 9,543,713. Job 109 is `paused` at cursor 9,543,714.

Alembic assertions in the Mission 13 through 21 tests now expect `0092_research_recoveries`. The behavior checks were not changed. `tests/test_mission13_page.py` still raises `rejected dataset` because its window includes that gap. That test was not rewritten.

The research server on 127.0.0.1:8766 was left running. The Mission 16 decision remains `FAIL`. Live execution is not authorized.
