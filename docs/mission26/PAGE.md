# Mission 26 page

`/btbs` has a read-only Observability section after Quality assurance. An empty section says `No stored observability.` Stored rows show `unknown`, `unverified`, `FAIL`, `NOT_EVALUATED`, `observed`, `hypothesized`, `unresolved`, and `not_authorized`. POST `/btbs` stays 405. The page does not show the security or resilience readings.

`tests/test_mission26_page.py` passed and rolled the rows back. The research server on 127.0.0.1:8766 was restarted so the section loads. Unsigned `/btbs` returns to sign-in.
