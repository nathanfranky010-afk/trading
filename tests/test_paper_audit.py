"""Review provenance is the signed-in admin. A typed name is not accepted."""

from app.auth.service import Principal
from app.core.errors import ConfigError
from app.paper.audit import CONSEQUENTIAL, TRANSITIONS, confirmed, review_actor


def test_a_viewer_cannot_review_and_the_admin_name_is_used() -> None:
    viewer = Principal(1, "reader", "viewer", "session")
    admin = Principal(2, "ada", "admin", "session")
    try:
        review_actor(viewer)
    except ConfigError as exc:
        assert str(exc) == "role"
    else:
        raise AssertionError("viewer was accepted")
    assert review_actor(admin) == "ada"
    try:
        review_actor(Principal(3, "  ", "admin", "session"))
    except ConfigError as exc:
        assert str(exc) == "reviewer"
    else:
        raise AssertionError("blank admin was accepted")


def test_consequential_actions_need_confirmation_and_request_does_not() -> None:
    for action in ("approve", "revoke_strategy", "validate", "reject", "revoke_signal", "arm"):
        try:
            confirmed({}, action)
        except ConfigError as exc:
            assert str(exc) == "confirm"
        else:
            raise AssertionError(action)
        confirmed({"confirm": "on"}, action)
    confirmed({}, "request")
    confirmed({}, "save")
    assert "request" not in CONSEQUENTIAL


def test_the_paper_page_lists_every_control_and_ignores_a_typed_name() -> None:
    from app.api.btps_page import _transition_table

    body = _transition_table()
    for row in TRANSITIONS:
        assert row.control in body
    page = open("app/api/btps_page.py", encoding="utf-8").read()
    route = open("app/api/app.py", encoding="utf-8").read()
    assert 'name="operator"' not in page
    assert "review_actor(CURRENT.get())" in route


def test_the_paper_guide_names_each_step_and_keeps_confirmation() -> None:
    from datetime import datetime, timezone

    from app.api.app import _review_expiry, _signal_ids
    from app.api.btps_page import BLOCKERS

    page = open("app/api/btps_page.py", encoding="utf-8").read()
    for title in ("Create the account", "Set risk", "Approve a strategy", "Validate BUY signals", "Arm and run"):
        assert title in page
    assert "Confirm this review" in page
    assert "Confirm this arming" in page
    assert "name=\"execution_enabled\"" not in page
    for _code, (title, action, href) in BLOCKERS.items():
        assert title and action and href.startswith(("/", "#"))
    assert _signal_ids({"signal_id": "one"}) == ["one"]
    assert _signal_ids({"signal_ids": "one\ntwo", "signal_id": "one"}) == ["one", "two"]
    moment = datetime(2026, 11, 29, tzinfo=timezone.utc)
    assert _review_expiry({"expiry_preset": "24h"}, moment) == datetime(2026, 11, 30, tzinfo=timezone.utc)
    assert _review_expiry({"expires_at": "2026-11-29T01:00", "expiry_preset": "24h"}, moment) == datetime(
        2026, 11, 29, 1, 0, tzinfo=timezone.utc
    )
    try:
        _review_expiry({"expires_at": "not-a-date", "expiry_preset": "24h"}, moment)
    except ConfigError as exc:
        assert str(exc) == "expiry"
    else:
        raise AssertionError("a bad expiry was accepted")


def test_paper_form_codes_become_sentences_with_a_step() -> None:
    from app.api.btps_page import BLOCKERS, plain_error

    for code in ("confirm", "expiry", "evidence", "version_id", "signal_id", "unapproved_strategy", "wallet"):
        known = plain_error(code)
        assert known is not None
        title, action, href = known
        assert title and action and href.startswith(("/", "#"))
        assert title != code
    assert plain_error("risk budget and stop distance are set together") is None
    assert set(BLOCKERS) == {"no_ingestion", "short_history", "no_strategy_approval", "unarmed"}


def test_each_control_names_its_entity_and_refusal() -> None:
    actions = [row.action for row in TRANSITIONS]
    assert actions == ["save", "arm", "approve", "revoke_strategy", "request", "validate", "reject", "revoke_signal"]
    assert all(row.entity and row.allowed and row.effect and row.refusal for row in TRANSITIONS)
