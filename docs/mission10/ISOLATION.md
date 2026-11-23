# Mission 10 Phase 07 isolation

`tests/test_mission10_isolation.py` reads source. It opens no database and no chain. `execution_enabled` stays false.

`app/blockchain`, `app/paper`, `app/risk`, and `app/execution` contain none of the signing or submission tokens in that test. The only `import bittensor` statement is in `app/blockchain/sdk.py`. The only `sim_swap` names in those four packages are the two read calls `sim_swap_tao_for_alpha` and `sim_swap_alpha_for_tao` in `app/blockchain/market.py`.

`app/api/research.py` opens `research_database_url()`. That function reads `BTIS_RESEARCH_DATABASE_URL`, then `BTIS_TEST_DATABASE_URL`. A process that supplies only `BTIS_DATABASE_URL` raises `ConfigError` before a page engine is built. When both the worker URL and `BTIS_TEST_DATABASE_URL` are present, the research function returns the test URL.

The older whole-application scan in `tests/test_boundary.py` still matches four `session.execute` calls. Each one is a `select`: `app/backtesting/runner.py` loads stored actions, `app/api/btss_read.py` loads checkpoint blocks, `app/strategy/publish.py` loads block times, and `app/api/dashboard.py` counts stored quality issues. This phase did not rewrite them. The dry-run and paper signing tests that were already in the suite passed with the new scan.
