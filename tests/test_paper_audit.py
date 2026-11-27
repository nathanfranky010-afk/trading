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


def test_each_control_names_its_entity_and_refusal() -> None:
    actions = [row.action for row in TRANSITIONS]
    assert actions == ["save", "arm", "approve", "revoke_strategy", "request", "validate", "reject", "revoke_signal"]
    assert all(row.entity and row.allowed and row.effect and row.refusal for row in TRANSITIONS)
