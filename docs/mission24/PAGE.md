# Mission 24 page

`/btbs` has a read-only Agents section. An empty section says `No stored research agent.` A stored section shows `uncontracted`, `not_scheduled`, `unverified`, `not_authorized`, `NOT_EVALUATED`, `abstained`, `unresolved`, and `refused`. POST `/btbs` stays 405. The research server was restarted so the section can load. Unsigned `/btbs` returns to sign-in.

`tests/test_mission24_page.py` passed and rolled the rows back.
