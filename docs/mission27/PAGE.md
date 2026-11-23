# Mission 27 page

`/btbs` has a read-only Disaster recovery section after Observability. An empty section says `No stored disaster recovery.` Stored rows show `unknown`, `unverified`, `FAIL`, `NOT_EVALUATED`, `not_authorized`, and `not_run`. POST `/btbs` stays 405. The page does not show the security reading.

`tests/test_mission27_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.
