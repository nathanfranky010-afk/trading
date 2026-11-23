# Mission 16 registry

`register` in `app/backtesting/certification.py` stores sixteen certification requirements at policy `m16-cert-v1`. Eleven are critical, including chain continuity, the governance gate, signing isolation, and the release decision. Five latency readings are noncritical. `execution_enabled` stays false.

Every stored state is `NOT_EVALUATED`. The evidence is that no certification evidence is stored. No row is `PASS`. An expiry is empty. A second call returns the same rows. A blank operator is refused.

`tests/test_mission16_registry.py` passed and rolled the rows back. `btis_test` is revision `0037_certification_requirements`.
