"""Save paper settings from the research page. Live execution stays off.

Opening TAO is the one virtual deposit. The same account name and the same amount
returns the existing account. A second amount is refused so the form cannot mint
more capital.

The configured TAO size applies to fixed buys and partial exits. Opt-in
percentage buys use the account policy and an exact-size runtime quote instead.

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
from fractions import Fraction

from sqlalchemy.orm import Session

from app.core.errors import ConfigError
from app.database.models.btps import PaperWorker
from app.paper.account import AccountSnapshot, open_account
from app.paper.boundary import MODES, authorize, rejected_identifier
from app.paper.policy import FLAGS, apply_policy
from app.paper.replay import open_replay
from app.risk.decision import MAX_SPOT_AGE_BLOCKS, Policy
from app.risk.capital import CAPITAL_RATIOS, CapitalLimits, ratio
from app.risk.store import ensure_policy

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
    policy: Policy,
    arm_worker: bool,
    updated_at: datetime,
    approve_capital_risk: bool = False,
    explicit_sizing_mode: bool = True,
) -> AccountSnapshot:
    """Open or reuse the virtual account, then store the worker paused or running."""
    if order_size_rao not in allowed_sizes_rao:
        raise ConfigError("order size must be one of the configured quote sizes")
    if (risk_budget is None) != (stop_distance is None):
        raise ConfigError("risk budget and stop distance are set together")
    if risk_budget is not None:
        ratio(risk_budget, "risk budget")
        ratio(stop_distance, "stop distance")
    if policy.capital is not None and (risk_budget, stop_distance) != (policy.risk_budget, policy.stop_distance):
        raise ConfigError("capital policy does not match the approved risk budget and stop distance")
    with session.begin_nested():
        account = open_account(session, name, initial_tao_rao, updated_at)
        _save_worker(session, account.account_id, order_size_rao, risk_budget, stop_distance,
                     policy, arm_worker, updated_at, approve_capital_risk, explicit_sizing_mode)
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
    policy: Policy
    range_start: int | None
    range_end: int | None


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
    risk_budget = _optional_ratio(fields.get("risk_budget", ""), "risk budget")
    stop_distance = _optional_ratio(fields.get("stop_distance", ""), "stop distance")
    start, end = _range(fields)
    return PaperSettingsForm(
        name=name,
        initial_tao_rao=initial_tao_rao,
        order_size_rao=int(size_text) * int(RAO_PER_TAO),
        risk_budget=risk_budget,
        stop_distance=stop_distance,
        arm_worker=fields.get("arm", "") == "on",
        mode=mode,
        run_id=run_id,
        policy=_policy(fields, risk_budget, stop_distance),
        range_start=start,
        range_end=end,
    )


def apply_settings_form(
    session: Session,
    fields: Mapping[str, str],
    allowed_sizes_tao: Sequence[int],
    updated_at: datetime,
) -> AccountSnapshot:
    """Store the submitted virtual account. This does not read the chain."""
    parsed = parse_settings_form(fields, allowed_sizes_tao)
    # A rejected run change must not leave a worker on the rejected policy, even
    # when a caller handles ConfigError and commits the rest of its transaction.
    with session.begin_nested():
        account = configure_account(
            session,
            name=parsed.name,
            initial_tao_rao=parsed.initial_tao_rao,
            order_size_rao=parsed.order_size_rao,
            allowed_sizes_rao={size * int(RAO_PER_TAO) for size in allowed_sizes_tao},
            risk_budget=parsed.risk_budget,
            stop_distance=parsed.stop_distance,
            policy=parsed.policy,
            arm_worker=parsed.arm_worker,
            updated_at=updated_at,
            approve_capital_risk=fields.get("approve_capital_risk") == "on",
            explicit_sizing_mode="sizing_mode" in fields,
        )
        authorize(session, parsed.mode, account.account_id, parsed.run_id)
        if parsed.range_start is not None and parsed.range_end is not None:
            if parsed.mode != "HISTORICAL_REPLAY":
                raise ConfigError("mode")
            open_replay(session, account.account_id, parsed.run_id, parsed.range_start, parsed.range_end,
                        parsed.order_size_rao, parsed.policy, updated_at)
    return account


def _tao_rao(text: str, label: str) -> int:
    raw = text.strip()
    if not raw:
        raise ConfigError(f"{label} is required")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ConfigError(f"{label} must be a decimal number of TAO") from None
    if not value.is_finite() or value <= 0 or value.adjusted() > 68:
        raise ConfigError(f"{label} must be positive")
    if value.adjusted() < -9:
        raise ConfigError(f"{label} has more than 9 decimal places")
    scaled = Fraction(value) * int(RAO_PER_TAO)
    if scaled.denominator != 1:
        raise ConfigError(f"{label} has more than 9 decimal places")
    return int(scaled)


def _policy(fields: Mapping[str, str], risk_budget: Decimal | None, stop_distance: Decimal | None) -> Policy:
    explicit = fields.get("policy_form") == "1"
    flags = {name: (fields.get(name) == "on") if explicit else True for name in FLAGS}
    mode = fields.get("sizing_mode", "fixed")
    if mode not in {"fixed", "percentage"}:
        raise ConfigError("choose fixed or percentage sizing")
    capital = None
    if mode == "percentage":
        positions = fields.get("max_positions", "").strip()
        if not positions.isascii() or not positions.isdigit() or len(positions) > 9:
            raise ConfigError("max_positions: enter a positive integer")
        capital = CapitalLimits(
            **{name: fields.get(name, "").strip() for name in CAPITAL_RATIOS},
            max_positions=int(positions), allow_scale_in=fields.get("allow_scale_in") == "on",
            valuation=fields.get("valuation", ""),
        )
    return Policy(
        enforce_reserve=flags["enforce_reserve"],
        require_expiry=flags["require_expiry"],
        require_quote=flags["require_quote"],
        require_regime=flags["require_regime"],
        require_correlation=flags["require_correlation"],
        require_volatility=flags["require_volatility"],
        require_drawdown=flags["require_drawdown"],
        max_spot_age_blocks=_spot_age(fields, explicit),
        max_drawdown_rao=_drawdown(fields.get("max_drawdown_tao", "")),
        risk_budget=risk_budget,
        stop_distance=stop_distance,
        capital=capital,
    )


def _spot_age(fields: Mapping[str, str], explicit: bool) -> int:
    raw = fields.get("max_spot_age_blocks", "").strip()
    if not raw:
        if explicit:
            raise ConfigError("spot age")
        return MAX_SPOT_AGE_BLOCKS
    if not raw.isdigit():
        raise ConfigError("spot age")
    return int(raw)


def _drawdown(text: str) -> int | None:
    raw = text.strip()
    if not raw:
        return None
    return _tao_rao(raw, "max drawdown")


def _range(fields: Mapping[str, str]) -> tuple[int | None, int | None]:
    start_text = fields.get("range_start", "").strip()
    end_text = fields.get("range_end", "").strip()
    if not start_text and not end_text:
        return None, None
    if not start_text.isdigit() or not end_text.isdigit():
        raise ConfigError("range")
    start, end = int(start_text), int(end_text)
    if start < 1 or end < start:
        raise ConfigError("range")
    return start, end


def _optional_ratio(text: str, label: str) -> Decimal | None:
    raw = text.strip()
    if not raw:
        return None
    return ratio(raw, label)


def _save_worker(
    session: Session,
    account_id: int,
    order_size_rao: int,
    risk_budget: Decimal | None,
    stop_distance: Decimal | None,
    policy: Policy,
    arm_worker: bool,
    updated_at: datetime,
    approve_capital_risk: bool,
    explicit_sizing_mode: bool,
) -> None:
    row = session.get(PaperWorker, account_id, with_for_update=True, populate_existing=True)
    if row is not None and row.status == "stopped":
        raise ConfigError("stopped")
    if row is not None and row.capital_policy is not None and not explicit_sizing_mode:
        raise ConfigError("choose a sizing mode explicitly to change a percentage account")
    if policy.capital is not None:
        if risk_budget is not None and not approve_capital_risk:
            prior = None if row is None else row.capital_policy
            doc = policy.capital_document()
            if prior is None or any(prior[name] != doc[name] for name in ("risk_budget", "stop_distance")):
                raise ConfigError("approve the independent risk budget and stop distance for percentage sizing")
        ensure_policy(session, policy)
    if row is None:
        row = PaperWorker(
            account_id=account_id,
            status="running" if arm_worker else "paused",
            requested_rao=order_size_rao,
            last_block=None,
            last_signal_id=None,
            execution_enabled=False,
            updated_at=updated_at,
        )
        session.add(row)
    else:
        row.requested_rao = order_size_rao
        row.execution_enabled = False
        row.updated_at = updated_at
        row.status = "running" if arm_worker else "paused"
    apply_policy(row, policy)
    row.risk_budget = risk_budget
    row.stop_distance = stop_distance
    session.flush()
