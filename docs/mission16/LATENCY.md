# Mission 16 latency

`certify_latency` in `app/backtesting/certification.py` stores the five latency requirements at `m16-latency-v1`. `execution_enabled` stays false.

Ingestion, analytics, signal, risk, and paper latency are each `NOT_EVALUATED`. The evidence is `not measured`. No throughput target and no elapsed-time number are stored. A second call returns the same rows.

`tests/test_mission16_latency.py` passed and rolled the rows back. The schema head stays `0037_certification_requirements`.
