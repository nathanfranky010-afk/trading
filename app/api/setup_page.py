"""Beginner setup. Each consequential step needs its own confirm. execution_enabled stays false."""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import layout
from app.auth.service import CURRENT
from app.config.loader import load_config
from app.core.errors import ConfigError
from app.database.models.btbs import BacktestRun
from app.database.models.btps import PaperAccount, PaperWorker
from app.database.models.btss import Strategy, StrategyReview, StrategyVersion
from app.paper.audit import confirmed, review_actor
from app.paper.settings import apply_settings_form
from app.paper.policy_validate import set_auto_validation
from app.paper.worker import resume
from app.setup.wizard import PROFILES, evidence_note, max_buy_tao, order_fits, profile_by_key, write_paper_account
from app.strategy.validation import approve_strategy

STEPS = ("check", "account", "strategy", "policy", "summary", "arm")
STEP_LABELS = {
    "check": "Check",
    "account": "Account",
    "strategy": "Strategy",
    "policy": "New signals",
    "summary": "Review",
    "arm": "Arm",
}


@dataclass
class SetupView:
    status: int
    body: str
    redirect: str | None = None


def render_setup(
    session: Session,
    *,
    step: str,
    account_id: int | None,
    error: str | None = None,
    environment: str = "",
    research_name: str = "",
    paper_name: str = "",
    config_dir: Path | None = None,
) -> SetupView:
    chosen = step if step in STEPS else "check"
    account = None if account_id is None else session.get(PaperAccount, account_id)
    if chosen != "check" and account is None and chosen != "account":
        chosen = "account"
    notice = layout.state_block(400, "invalid_argument", error) if error else ""
    nav = _step_nav(chosen, account_id)
    if chosen == "check":
        section = _check(environment, research_name, paper_name)
    elif chosen == "account":
        section = _account_form(account)
    elif chosen == "strategy":
        section = _strategy_form(session, account)
    elif chosen == "policy":
        section = _policy_form(session, account)
    elif chosen == "summary":
        section = _summary(session, account, config_dir)
    else:
        section = _arm_form(account)
    body = notice + nav + section
    return SetupView(200 if not error else 400, layout.page("Setup", body, active="/setup"))


def apply_setup(session: Session, form: dict[str, str], now: datetime, config_dir: Path) -> SetupView:
    step = form.get("step", "")
    try:
        if step == "account":
            account_id = _save_account(session, form, now)
            return SetupView(303, "", f"/setup?step=strategy&account={account_id}")
        account_id = int(form.get("account", ""))
        if step == "strategy":
            confirmed(form, "approve")
            _approve(session, form, now)
            return SetupView(303, "", f"/setup?step=policy&account={account_id}")
        if step == "policy":
            _save_policy(session, form, now)
            return SetupView(303, "", f"/setup?step=summary&account={account_id}")
        if step == "arm":
            confirmed(form, "arm")
            _arm(session, account_id, now, config_dir)
            return SetupView(303, "", f"/setup?step=arm&account={account_id}&armed=1")
    except (ConfigError, ValueError) as exc:
        account_raw = form.get("account", "")
        account_id = int(account_raw) if account_raw.isdigit() else None
        shown = "check" if step not in STEPS else step
        return render_setup(session, step=shown, account_id=account_id, error=plain_setup_error(str(exc)), config_dir=config_dir)
    return render_setup(session, step="check", account_id=None, error="That step is not part of setup.")


def _save_account(session: Session, form: dict[str, str], now: datetime) -> int:
    profile = profile_by_key(form.get("profile") or "beginner")
    opening = _decimal(form.get("opening_tao") or str(profile.opening_tao), "opening TAO")
    order_size = int(form.get("order_size_tao") or profile.order_size_tao)
    risk = _decimal(form.get("risk_budget") or str(profile.risk_budget), "risk budget")
    stop = _decimal(form.get("stop_distance") or str(profile.stop_distance), "stop distance")
    blocked = order_fits(opening, order_size, risk, stop)
    if blocked:
        raise ConfigError(blocked)
    name = (form.get("name") or profile.account_name).strip()
    run_id = (form.get("run_id") or profile.run_id).strip()
    account = apply_settings_form(
        session,
        {
            "name": name,
            "opening_tao": format(opening, "f"),
            "order_size_tao": str(order_size),
            "risk_budget": format(risk, "f"),
            "stop_distance": format(stop, "f"),
            "mode": "REALTIME_PAPER",
            "run_id": run_id,
        },
        load_config(require_database=False).quotes.sizes_tao,
        now,
    )
    return account.account_id


def _approve(session: Session, form: dict[str, str], now: datetime) -> None:
    version_id = int(form.get("version_id", ""))
    evidence = form.get("evidence", "")
    review = approve_strategy(session, version_id, review_actor(CURRENT.get()), evidence, now)
    raw = form.get("backtest_run_id", "").strip()
    if raw.isdigit():
        review.backtest_run_id = int(raw)
    review.execution_enabled = False
    session.flush()


def _save_policy(session: Session, form: dict[str, str], now: datetime) -> None:
    enabled = form.get("auto") == "on"
    if enabled:
        confirmed(form, "validate")
    hours = int(form.get("hours") or "24")
    limit = int(form.get("limit") or "10")
    if enabled and (hours < 1 or limit < 1):
        raise ConfigError("expiry")
    set_auto_validation(session, int(form["account"]), enabled, hours if enabled else None, limit if enabled else None, now)


def _arm(session: Session, account_id: int, now: datetime, config_dir: Path) -> str:
    account = session.get(PaperAccount, account_id)
    if account is None:
        raise ConfigError("paper account was not found")
    resume(session, account_id, now)
    worker = session.get(PaperWorker, account_id)
    if worker is not None:
        worker.execution_enabled = False
    write_paper_account(account.name, config_dir)
    return account.name


def plain_setup_error(code: str) -> str:
    hints = {
        "confirm": "Check the confirmation box for this step.",
        "role": "Sign in as an admin before approving a strategy.",
        "evidence": "Write what you reviewed, in your own words. A web address is refused.",
        "not_armed": "Save the account before changing the policy or arming.",
        "profile": "Choose Beginner or Small.",
    }
    return hints.get(code, code)


def _decimal(text: str, label: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ConfigError(f"{label} must be a decimal number of TAO") from None
    return value


def _step_nav(current: str, account_id: int | None) -> str:
    items = []
    for index, step in enumerate(STEPS, start=1):
        query = f"/setup?step={step}"
        if account_id is not None:
            query += f"&account={account_id}"
        mark = "next" if step == current else ""
        items.append(
            f'<li><span class="n {mark}">{index}</span><div><a href="{query}">{html.escape(STEP_LABELS[step])}</a></div></li>'
        )
    return '<ol class="steps">' + "".join(items) + "</ol>"


def _check(environment: str, research_name: str, paper_name: str) -> str:
    same = bool(research_name and paper_name and research_name == paper_name)
    rows = [
        ["Environment", layout.text(environment or "unset")],
        ["Research database", layout.text(research_name or None)],
        ["Paper database", layout.text(paper_name or None)],
        ["Same database", layout.text(same)],
        ["Live execution", layout.text(False)],
    ]
    hint = (
        "Point BTIS_ENVIRONMENT=test at one database whose name ends in _test. "
        "Do not use the production database btis. Restart this app after changing the environment."
        if not same
        else "The research pages and the paper worker can see the same rows."
    )
    return layout.section("1. Check the environment", layout.table(["Check", "Value"], rows) + '<p><a href="/setup?step=account">Continue</a></p>', hint)


def _account_form(account: PaperAccount | None) -> str:
    profile = PROFILES[0]
    largest = max_buy_tao(profile.opening_tao, profile.risk_budget, profile.stop_distance)
    name = account.name if account is not None else profile.account_name
    body = (
        f'<p class="field-help">Follow new blocks is selected for this wizard. '
        f"Beginner uses {profile.opening_tao} TAO, a {profile.order_size_tao} TAO order, r = {profile.risk_budget}, d = {profile.stop_distance}. "
        f"The largest buy is floor(equity × r / d) = {largest} TAO. A 1 TAO opening balance makes that floor 0, so every buy is refused.</p>"
        '<form class="settings" method="post" action="/setup">'
        '<input type="hidden" name="step" value="account">'
        '<input type="hidden" name="mode" value="REALTIME_PAPER">'
        "<label>Profile"
        '<select name="profile"><option value="beginner" selected>Beginner: 100 TAO, 1 TAO orders, r=0.01, d=0.05</option>'
        '<option value="small">Small: 50 TAO, 1 TAO orders, r=0.01, d=0.05</option></select></label>'
        f'<label>Account name <input name="name" required maxlength="100" value="{html.escape(name)}"></label>'
        f'<label>Run name <input name="run_id" required maxlength="100" value="{html.escape(profile.run_id)}"></label>'
        f'<label>Opening TAO <input name="opening_tao" required value="{profile.opening_tao}"></label>'
        f'<label>Order size, TAO <input name="order_size_tao" required value="{profile.order_size_tao}"></label>'
        f'<label>Risk budget r <input name="risk_budget" required value="{profile.risk_budget}"></label>'
        f'<label>Stop distance d <input name="stop_distance" required value="{profile.stop_distance}"></label>'
        '<p><button type="submit">Save account</button></p></form>'
    )
    return layout.section("2. Create the paper account", body, "Saving does not arm the worker and does not turn on live execution.")


def _strategy_form(session: Session, account: PaperAccount | None) -> str:
    versions = session.execute(
        select(StrategyVersion, Strategy.id).join(Strategy, Strategy.id == StrategyVersion.strategy_id).order_by(StrategyVersion.id.desc()).limit(50)
    ).all()
    choices = []
    for version, strategy_id in versions:
        run = session.scalars(
            select(BacktestRun).where(BacktestRun.strategy == strategy_id).order_by(BacktestRun.id.desc()).limit(1)
        ).first()
        note = evidence_note(
            strategy_id,
            version.version,
            None if run is None else run.id,
            None if run is None else run.status,
            None if run is None else run.from_block,
            None if run is None else run.to_block,
        )
        summary = "No stored backtest." if run is None else f"Backtest {run.id} {run.status}, blocks {run.from_block}–{run.to_block}."
        choices.append((version.id, strategy_id, version.version, summary, note, None if run is None else run.id))
    if not choices:
        return layout.section("3. Approve a strategy", '<p class="muted">No strategy version is stored on this database yet.</p>')
    first = choices[0]
    options = []
    for version_id, strategy_id, version, summary, _note, run_id in choices:
        options.append(
            f'<option value="{int(version_id)}" data-run="{"" if run_id is None else int(run_id)}">{html.escape(strategy_id)} {html.escape(version)} — {html.escape(summary)}</option>'
        )
    account_id = "" if account is None else str(account.id)
    body = (
        '<form class="settings" method="post" action="/setup">'
        '<input type="hidden" name="step" value="strategy">'
        f'<input type="hidden" name="account" value="{html.escape(account_id)}">'
        f'<input type="hidden" name="backtest_run_id" value="{"" if first[5] is None else int(first[5])}">'
        f'<label>Strategy <select name="version_id">{"".join(options)}</select></label>'
        f'<p class="field-help">{html.escape(first[3])}</p>'
        f'<label>Evidence <textarea name="evidence" maxlength="500" required rows="4">{html.escape(first[4])}</textarea></label>'
        '<p class="field-help">Edit the note in your own words. A web address is refused. Approving does not mark the strategy row validated and does not enable live execution.</p>'
        '<label><span><input type="checkbox" name="confirm" value="on"> Confirm this approval</span></label>'
        '<p><button type="submit">Approve version</button></p></form>'
    )
    return layout.section("3. Approve a strategy", body)


def _policy_form(session: Session, account: PaperAccount | None) -> str:
    worker = None if account is None else session.get(PaperWorker, account.id)
    enabled = worker is not None and bool(worker.auto_validate)
    account_id = "" if account is None else str(account.id)
    body = (
        '<form class="settings" method="post" action="/setup">'
        '<input type="hidden" name="step" value="policy">'
        f'<input type="hidden" name="account" value="{html.escape(account_id)}">'
        '<p class="field-help">Off is the starting choice. On validates only new BUY signals of an approved strategy, '
        "after this confirmation, up to the limit, with the expiry you set. Signals that already exist are left alone. "
        "This does not approve a strategy and does not enable live execution.</p>"
        f'<label><span><input type="checkbox" name="auto" value="on"{" checked" if enabled else ""}> Validate new BUY signals</span></label>'
        '<label>Expiry, hours <input name="hours" value="24"></label>'
        '<label>How many new signals at a time <input name="limit" value="10"></label>'
        '<label><span><input type="checkbox" name="confirm" value="on"> Confirm this validation policy</span></label>'
        '<p><button type="submit">Save policy</button></p></form>'
    )
    return layout.section("4. New-signal validation", body)


def _summary(session: Session, account: PaperAccount | None, config_dir: Path | None) -> str:
    if account is None:
        return layout.section("5. Review", '<p class="muted">Save an account first.</p>')
    worker = session.get(PaperWorker, account.id)
    review = session.scalars(select(StrategyReview).where(StrategyReview.status == "APPROVED").order_by(StrategyReview.id.desc()).limit(1)).first()
    rows = [
        ["Account", layout.text(account.name)],
        ["Mode", layout.text(account.mode)],
        ["Opening TAO", layout.tao(account.initial_tao_rao)],
        ["Worker", layout.text(None if worker is None else worker.status)],
        ["New-signal policy", layout.text(bool(worker.auto_validate) if worker is not None else False)],
        ["Latest approval", layout.text(None if review is None else review.version_id)],
        ["Backtest link", layout.text(None if review is None else review.backtest_run_id)],
        ["execution_enabled", layout.text(False)],
    ]
    link = f"/setup?step=arm&account={account.id}"
    where = "" if config_dir is None else f" The launcher file will be {config_dir / 'paper-account'}."
    return layout.section("5. Review", layout.table(["Field", "Value"], rows) + f'<p><a href="{link}">Continue to arm</a></p>', "Nothing is armed on this page." + where)


def _arm_form(account: PaperAccount | None) -> str:
    if account is None:
        return layout.section("6. Arm", '<p class="muted">Save an account first.</p>')
    command = f"python -m app.workers.paper --follow --account {account.name}"
    body = (
        '<form class="settings" method="post" action="/setup">'
        '<input type="hidden" name="step" value="arm">'
        f'<input type="hidden" name="account" value="{int(account.id)}">'
        f'<p>Arming sets the paper worker to running and writes the account name for the launcher. Live execution stays off.</p>'
        f'<p><code>{html.escape(command)}</code></p>'
        '<label><span><input type="checkbox" name="confirm" value="on"> Confirm this arming</span></label>'
        '<p><button type="submit">Arm</button></p></form>'
    )
    return layout.section("6. Arm", body, "The confirm box is required. This button does not enable BTES live execution.")
