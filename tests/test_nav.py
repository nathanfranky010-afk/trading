"""The research shell keeps five beginner links and hides the rest."""

from fastapi.testclient import TestClient

from app.api.app import create_app
from app.api.home import next_step
from app.api.layout import PRIMARY_NAV, page
from app.auth.service import CURRENT, Principal


def test_primary_nav_is_five_plain_links_and_admin_is_in_the_user_menu() -> None:
    assert [name for _href, name in PRIMARY_NAV] == ["Home", "Setup", "Signals", "Paper trading", "Backtests"]
    token = CURRENT.set(Principal(1, "denise", "admin", "session"))
    try:
        html = page("Home", "<p>Next</p>", active="/btps")
    finally:
        CURRENT.reset(token)
    tabs = html.split('<details class="more"')[0]
    assert tabs.count('class="tab') == 5
    assert "Paper trading" in tabs
    assert "Admin" not in tabs
    assert "READINESS" not in html
    user = html.split('<details class="user"')[1]
    assert "Strategy settings" in user
    assert "Admin" in user
    assert "Sign out" in user
    assert 'href="/readiness"' in html
    assert 'href="/desk"' in html
    assert 'href="/btes"' in html
    assert 'class="tab active" href="/btps"' in html


def test_the_home_next_step_follows_setup() -> None:
    assert next_step(has_account=False, approved=False, running=False, account_id=None)[1] == "/setup?step=account"
    assert next_step(has_account=True, approved=False, running=False, account_id=4)[1] == "/setup?step=strategy&account=4"
    assert next_step(has_account=True, approved=True, running=False, account_id=4)[1] == "/setup?step=arm&account=4"
    assert next_step(has_account=True, approved=True, running=True, account_id=4)[1].startswith("/btps?account=4")


def test_plain_paths_redirect_to_the_existing_pages() -> None:
    client = TestClient(create_app(lambda: None, auth=None))
    for path, target in (("/paper", "/btps"), ("/signals", "/btss"), ("/backtests", "/btbs")):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == target
