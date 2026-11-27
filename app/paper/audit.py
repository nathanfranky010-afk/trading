"""Who may record a paper review, and what each control is allowed to change.

The strategy row stays UNVALIDATED. execution_enabled stays false.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from app.auth.service import Principal
from app.core.errors import ConfigError

CONSEQUENTIAL = frozenset({"approve", "revoke_strategy", "validate", "reject", "revoke_signal", "arm"})


@dataclass(frozen=True)
class Transition:
    action: str
    control: str
    entity: str
    allowed: str
    effect: str
    refusal: str


TRANSITIONS = (
    Transition(
        "save",
        "Save paper settings",
        "paper account",
        "A new name, or the same name with the same opening TAO.",
        "Stores the account and leaves the worker paused. execution_enabled stays false.",
        "A second opening amount, a quote size that is not stored, one of risk budget or stop distance, or a run id that contains a URL.",
    ),
    Transition(
        "arm",
        "Arm paper worker",
        "paper worker",
        "The worker is absent, paused, or already running. A stopped worker stays stopped.",
        "Sets the worker to running. It does not validate a signal or approve a strategy.",
        "stopped, or the confirmation box is clear.",
    ),
    Transition(
        "approve",
        "Approve version",
        "strategy version",
        "The version is stored. A repeat returns the stored approval.",
        "One APPROVED review. The strategy row stays UNVALIDATED.",
        "role, reviewer, evidence, missing_version, confirm.",
    ),
    Transition(
        "revoke_strategy",
        "Revoke version",
        "strategy version",
        "The latest review is APPROVED.",
        "One REVOKED review. Later validation of its signals is refused.",
        "not_approved, role, evidence, confirm.",
    ),
    Transition(
        "request",
        "Request review",
        "signal",
        "UNVALIDATED, REJECTED, or EXPIRED. A pending signal returns the same row.",
        "validation_status becomes VALIDATION_PENDING.",
        "role, operator, missing_signal, not_an_order, or a status that is already VALIDATED or REVOKED.",
    ),
    Transition(
        "validate",
        "Validate",
        "signal",
        "UNVALIDATED or VALIDATION_PENDING, and the version's latest review is APPROVED.",
        "validation_status becomes VALIDATED and the submitted expiry is stored. The same expiry returns the same row.",
        "unapproved_strategy, expiry, already_validated, role, confirm.",
    ),
    Transition(
        "reject",
        "Reject",
        "signal",
        "VALIDATION_PENDING. A rejected signal returns the same row.",
        "validation_status becomes REJECTED.",
        "not_pending, role, confirm.",
    ),
    Transition(
        "revoke_signal",
        "Revoke signal",
        "signal",
        "VALIDATED. A revoked signal returns the same row.",
        "validation_status becomes REVOKED. A later fill is refused.",
        "not_validated, role, confirm.",
    ),
)


def review_actor(principal: Principal | None) -> str:
    """The signed-in admin. A typed name is not accepted."""
    if principal is None or not principal.is_admin:
        raise ConfigError("role")
    name = principal.username.strip()
    if not name:
        raise ConfigError("reviewer")
    return name


def confirmed(fields: Mapping[str, str], action: str) -> None:
    if action in CONSEQUENTIAL and fields.get("confirm") != "on":
        raise ConfigError("confirm")
