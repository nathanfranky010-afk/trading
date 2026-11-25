"""Save paper settings from the research page. Live execution stays off.

Opening TAO is the one virtual deposit. The same account name and the same amount
returns the existing account. A second amount is refused so the form cannot mint
more capital.

Order size is the TAO quantity the paper worker asks to trade. Quotes are stored
only for the configured sizes, so a different size cannot fill.

Risk budget `r` and stop distance `d` are the policy inputs. Permitted size is
floor(equity * r / d) rao. Leave both blank and every buy is refused with
`risk_budget_not_configured`. Setting only one of them is refused.

Saving stores the worker as paused. Arming sets it to running. Neither validates
a signal, approves a strategy, nor sets execution_enabled.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btps import PaperWorker
from app.paper.account import AccountSnapshot, open_account
from app.paper.boundary import MODES, authorize, rejected_identifier

RAO_PER_TAO = Decimal(1_000_000_000)


def configure_account(
    session: Session,
    *,
    name: str,
    initial_tao_rao: int,
    order_size_rao: int,
    allowed_sizes_rao: set[int],
    risk_budget: Decimal | None,
    stop_distance: Decimal | None,
    arm_worker: bool,
    updated_at: datetime,
) -> AccountSnapshot:
    """Open or reuse the virtual account, then store the worker paused or running."""
    if order_size_rao not in allowed_sizes_rao:
        raise ConfigError("order size must be one of the configured quote sizes")
    if (risk_budget is None) != (stop_distance is None):
        raise ConfigError("risk budget and stop distance are set together")
    if risk_budget is not None and (risk_budget <= 0 or stop_distance is None or stop_distance <= 0):
        raise ConfigError("risk budget and stop distance must be positive")
    account = open_account(session, name, initial_tao_rao, updated_at)
    _save_worker(
        session,
        account.account_id,
        order_size_rao,
        risk_budget,
        stop_distance,
        arm_worker,
        updated_at,
    )
    return account


@dataclass(frozen=True)
class PaperSettingsForm:
    name: str
    initial_tao_rao: int
    order_size_rao: int
    risk_budget: Decimal | None
    stop_distance: Decimal | None
    arm_worker: bool
    mode: str
    run_id: str


def parse_settings_form(fields: Mapping[str, str], allowed_sizes_tao: Sequence[int]) -> PaperSettingsForm:
    """Read one submitted form. A posted execution flag is ignored."""
    name = fields.get("name", "").strip()
    if not name or len(name) > 100:
        raise ConfigError("account name must be 1-100 characters")
    initial_tao_rao = _tao_rao(fields.get("opening_tao", ""), "opening TAO")
    size_text = fields.get("order_size_tao", "").strip()
    allowed = {int(size) for size in allowed_sizes_tao}
    if not size_text.isdigit() or int(size_text) not in allowed:
        raise ConfigError("order size must be one of the configured quote sizes")
    mode = fields.get("mode", "").strip()
    if mode not in MODES:
        raise ConfigError("mode")
    run_id = fields.get("run_id", "").strip()
    if not run_id or rejected_identifier(run_id):
        raise ConfigError("run_id")
    return PaperSettingsForm(
        name=name,
        initial_tao_rao=initial_tao_rao,
        order_size_rao=int(size_text) * int(RAO_PER_TAO),
        risk_budget=_optional_ratio(fields.get("risk_budget", ""), "risk budget"),
        stop_distance=_optional_ratio(fields.get("stop_distance", ""), "stop distance"),
        arm_worker=fields.get("arm", "") == "on",
        mode=mode,
        run_id=run_id,
    )


def apply_settings_form(
    session: Session,
    fields: Mapping[str, str],
    allowed_sizes_tao: Sequence[int],
    updated_at: datetime,
) -> AccountSnapshot:
    """Store the submitted virtual account. This does not read the chain."""
    parsed = parse_settings_form(fields, allowed_sizes_tao)
    account = configure_account(
        session,
        name=parsed.name,
        initial_tao_rao=parsed.initial_tao_rao,
        order_size_rao=parsed.order_size_rao,
        allowed_sizes_rao={size * int(RAO_PER_TAO) for size in allowed_sizes_tao},
        risk_budget=parsed.risk_budget,
        stop_distance=parsed.stop_distance,
        arm_worker=parsed.arm_worker,
        updated_at=updated_at,
    )
    authorize(session, parsed.mode, account.account_id, parsed.run_id)
    return account


def _tao_rao(text: str, label: str) -> int:
    raw = text.strip()
    if not raw:
        raise ConfigError(f"{label} is required")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ConfigError(f"{label} must be a decimal number of TAO") from None
    if value <= 0:
        raise ConfigError(f"{label} must be positive")
    scaled = value * RAO_PER_TAO
    if scaled != scaled.to_integral_value():
        raise ConfigError(f"{label} has more than 9 decimal places")
    return int(scaled)


def _optional_ratio(text: str, label: str) -> Decimal | None:
    raw = text.strip()
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ConfigError(f"{label} must be a decimal fraction") from None
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -18:
        raise ConfigError(f"{label} has more than 18 decimal places")
    return value


def _save_worker(
    session: Session,
    account_id: int,
    order_size_rao: int,
    risk_budget: Decimal | None,
    stop_distance: Decimal | None,
    arm_worker: bool,
    updated_at: datetime,
) -> None:
    row = session.get(PaperWorker, account_id)
    if row is not None and row.status == "stopped":
        raise ConfigError("stopped")
    if row is None:
        session.add(
            PaperWorker(
                account_id=account_id,
                status="running" if arm_worker else "paused",
                requested_rao=order_size_rao,
                risk_budget=risk_budget,
                stop_distance=stop_distance,
                last_block=None,
                last_signal_id=None,
                execution_enabled=False,
                updated_at=updated_at,
            )
        )
        session.flush()
        return
    row.requested_rao = order_size_rao
    row.risk_budget = risk_budget
    row.stop_distance = stop_distance
    row.execution_enabled = False
    row.updated_at = updated_at
    row.status = "running" if arm_worker else "paused"
    session.flush()
