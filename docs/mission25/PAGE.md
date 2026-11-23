# Mission 25 page

`/btbs` has a read-only Quality assurance section. An empty section says `No stored quality assurance.` A stored section shows `uncontracted`, `NOT_EVALUATED`, `unverified`, `unresolved`, `refused`, `ineligible`, `REJECTED`, and `preserved`. `CERTIFIED` stays out of the state column. POST `/btbs` stays 405. The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.

`tests/test_mission25_page.py` passed and rolled the rows back.
