# Mission 14 page

`/btbs` reads the stored monitor rows and does not write them. While those tables are empty, the Monitor section says `No stored monitor.`

After the baseline, evaluation, drift, quality, action, lifecycle, and incident rows are stored, the page shows `INSUFFICIENT_DATA`, `data_quality`, the block action, `missing_expiry`, `CANDIDATE`, and `analytics_checkpoint_behind`. A missing reference P&L and Sharpe render as withheld. The regime label stays empty. POST on the page is refused.

`tests/test_mission14_page.py` passed and rolled the rows back. The portfolio page test passed with the new section. Unsigned `GET /btbs` on `127.0.0.1:8766` returns to the sign-in page. The signed-in monitor section was checked through the test client.
