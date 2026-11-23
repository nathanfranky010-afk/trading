# Mission 25 lifecycle

`record_lifecycle` in `app/backtesting/research_qa.py` stores one reading at `m25-lifecycle-v1`. `execution_enabled` stays false.

The state is `REJECTED`. The names `DRAFT`, `EVALUATING`, `ELIGIBLE_FOR_REVIEW`, `CERTIFIED`, `RESTRICTED`, `SUSPENDED`, `EXPIRED`, and `REVOKED` stay unwritten. Self-certification, inherited approval, and human approval stay false. A second call returns the same row.

`tests/test_mission25_lifecycle.py` passed and rolled the rows back.
