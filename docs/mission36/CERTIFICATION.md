# Mission 36 certification

Operations certification is `m36-certification-v1` and `not_authorized`. Lineage and replay stay `FAIL`. The ledger stays `INSUFFICIENT_DATA`. Reviewer count is 0. Certified stays false. This reading does not certify operations.

The table is `btbs.integration_certifications`. The revision is `0280_ops_certification` because the longer name does not fit the 32-character alembic version column. `tests/test_mission36_certification.py` passed and rolled the row back.
