# Mission 22 page

`/btbs` has a read-only Release section. An empty database shows `No stored paper release.` Stored rows show `REJECTED`, `ineligible`, `refused`, `FAIL`, `not_opened`, `NOT_EVALUATED`, and `not_transitioned`. `POST /btbs` returns 405. `execution_enabled` stays false.

`tests/test_mission22_page.py` passed and rolled the rows back. `btis_test` is revision `0103_paper_release_reliabilities`.
