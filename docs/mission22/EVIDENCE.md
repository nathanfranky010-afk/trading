# Mission 22 evidence

`record_evidence` in `app/backtesting/paper_release.py` stores one reading at `m22-evidence-v1`. `execution_enabled` stays false.

The state is `ineligible`. Accepted research datasets are 0. The holdout is not searched. `cross_subnet` stays false. Significance stays empty. Run 82 remains −19,248,739 rao and is not copied into this row. A second call returns the same row.

`tests/test_mission22_evidence.py` passed and rolled the row back. `btis_test` is revision `0094_paper_release_evidence`.
