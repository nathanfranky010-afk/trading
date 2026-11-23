# Mission 20 acceptance

Twenty-seven tests passed on 2026-11-23 and rolled their rows back. `execution_enabled` stays false. The chain was not signed. Production was not migrated. Job 109 was not restarted.

The run was the thirteen Mission 20 tests, the eleven Mission 16 certification tests, and `tests/test_mission10_isolation.py`. Schema tests that expect revision `0005` were not run.

After the rollback, `btis_test` is revision `0080_regime_certifications`. Regime datasets, taxonomies, classifications, transitions, forecasts, suitability rows, predictive-risk rows, adaptations, walks, comparisons, model lifecycles, certifications, research datasets, and certification results are 0. Paper accounts and dry-run orders are 0. No signal has execution enabled, and no strategy is `VALIDATED`. The chain still has one gap of 5,637 blocks after 9,543,713. Job 109 is `paused` at cursor 9,543,714.

Alembic assertions in the Mission 13 through 20 tests now expect `0080_regime_certifications`. The behavior checks were not changed. `tests/test_mission13_page.py` still raises `rejected dataset` because its window includes that gap. That test was not rewritten.

The research server on 127.0.0.1:8766 was left running. The Mission 16 decision remains `FAIL`. Live execution is not authorized.
