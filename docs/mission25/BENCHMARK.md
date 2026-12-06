Superseded on 2026-12-06 (America/New_York). Missions 21, 24, and 25 are replaced by docs/research-agent/SPEC_V2.md. This file is historical and is not deleted.

# Mission 25 benchmarks

`record_benchmark` in `app/backtesting/research_qa.py` stores one reading at `m25-benchmark-v1`. `execution_enabled` stays false.

The state is `NOT_EVALUATED`. Known-valid cases are 0. The known-invalid case is the gap of 5,301 blocks after 9,544,049. No fixture block was fabricated. The suite was not used to tune an agent. Coverage stays empty. A second call returns the same row.

`tests/test_mission25_benchmark.py` passed and rolled the rows back.
