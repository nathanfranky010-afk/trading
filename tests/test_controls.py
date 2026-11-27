"""The control matrix matches the pages, and a subnet trace keeps its ids."""

from pathlib import Path

from app.api.auth_web import _safe_next
from app.api.controls import CONTROLS
from app.api.dashboard import trace_links


def test_every_control_marker_is_still_in_its_file() -> None:
    root = Path(__file__).parents[1]
    for row in CONTROLS:
        text = (root / row.file).read_text(encoding="utf-8")
        assert row.marker in text, row.label
        assert row.route.startswith("/")
        assert row.reads
        assert row.mutates


def test_the_subnet_trace_keeps_the_lifecycle_and_netuid() -> None:
    body = trace_links(17, 4)
    assert 'href="/btss?lifecycle_id=17"' in body
    assert 'href="/btbs?netuid=4"' in body
    assert 'href="/btrs"' in body
    assert "lifecycle_id=4" not in body


def test_sign_in_returns_only_to_a_local_path() -> None:
    assert _safe_next("/btss?lifecycle_id=17") == "/btss?lifecycle_id=17"
    assert _safe_next("//example") == "/"
    assert _safe_next("https://example") == "/"


def test_admin_token_actions_require_the_admin_role() -> None:
    text = Path("app/api/auth_web.py").read_text(encoding="utf-8")
    assert 'not principal.is_admin' in text
    assert '"/admin"' in text
