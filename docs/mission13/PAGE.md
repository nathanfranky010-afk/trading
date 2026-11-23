# Mission 13 page

`/btbs` reads the stored portfolio rows and does not write them. While those tables are empty, the Portfolio section says `No stored portfolio.`

After the candidate, book, method, proposal, rebalance, experiment, and attribution rows are stored, the page shows the rejected rules, including `regimes_absent`, the `m13-cash-v1` book, the cash weight of 10,000 basis points, `equal_weight` applied, the `missing_expiry` rejection, the `unchanged` rebalance, and the `not_opened` experiment. A missing net P&L and Sharpe render as withheld. POST on the page is refused.

`tests/test_mission13_page.py` passed and rolled the rows back. The existing simulations page test passed with the new section. Unsigned `GET /btbs` on `127.0.0.1:8766` returns to the sign-in page. The signed-in portfolio section was checked through the test client.
