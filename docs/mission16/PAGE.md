# Mission 16 page

`/btbs` reads the stored certification rows and does not write them. While those tables are empty, the Certification section says `No stored certification.`

After the registry is stored, the page shows `NOT_EVALUATED` and does not show `PASS`. After the fee check is stored, the page shows `PASS` and `checked 6; matched 6; unevaluated 0`. POST on the page is refused.

`tests/test_mission16_page.py` passed and rolled the rows back. Unsigned `GET /btbs` on `127.0.0.1:8766` returns to the sign-in page. The signed-in certification section was checked through the test client.
