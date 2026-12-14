"""Paper accounts and the settings form. Figures come from stored rows. The page does not submit a chain transaction."""

from __future__ import annotations

import html
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import layout
from app.api.data_source import source_line
from app.config.loader import load_config
from app.database.models.btss import Strategy, StrategyReview, StrategySignal, StrategyVersion
from app.database.models.btps import (
    PaperAccount,
    PaperAlert,
    PaperFill,
    PaperOrder,
    PaperReplayRun,
    PaperSnapshot,
    PaperWorker,
)
from app.auth.service import CURRENT
from app.paper.acceptance import operational_status
from app.paper.account import snapshot
from app.paper.audit import TRANSITIONS
from app.paper.database import STORE_PAPER, STORE_RESEARCH
from app.paper.policy import FLAGS, stored_policy
from app.paper.readiness import survey
from app.risk.decision import MAX_SPOT_AGE_BLOCKS, POLICY_VERSION


def render_btps(
    session: Session,
    *,
    account_id: int | None,
    error: str | None = None,
    form: dict[str, str] | None = None,
    strategy: str | None = None,
    netuid: int | None = None,
    paper: Session | None = None,
    store: str = STORE_RESEARCH,
    research_name: str = "",
    paper_name: str = "",
    paper_error: str | None = None,
) -> tuple[int, str]:
    chosen = store if store in {STORE_RESEARCH, STORE_PAPER} else STORE_RESEARCH
    active = paper if chosen == STORE_PAPER and paper is not None else session
    view_id = None if chosen == STORE_PAPER and paper is None and paper_error else account_id
    accounts = _account_rows(session, paper, research_name, paper_name)
    notice = _notice(error) if error else ""
    if paper_error and not error:
        notice = _notice(paper_error) + notice
    parts = [
        source_line(active, kind="live" if chosen == STORE_PAPER else "historical"),
        notice,
        _setup_section(active, view_id),
    ]
    status = 200
    if view_id is not None:
        account = active.get(PaperAccount, view_id)
        if account is None:
            parts.append(layout.state_block(404, "not_found", "Paper account was not found."))
            status = 404
        else:
            label = paper_name if chosen == STORE_PAPER and paper is not None else research_name
            parts.append(_detail(active, account, label))
    where = paper_name or "the paper database" if chosen == STORE_PAPER else research_name or "the research database"
    parts.extend(
        [
            layout.section(
                "What is blocking a run",
                _blocker_section(active),
                "Real historical and real-time paper stay blocked until ingestion, warm-up, a human strategy approval, and an armed account are all present. This page cannot turn on live execution.",
            ),
            layout.section("Settings", _settings_form(active, view_id, form, research_name, paper_name)),
            layout.section(
                "Strategy and signals",
                _review_form(active, view_id, strategy=strategy, netuid=netuid, store=chosen),
                f"Approval and validation on this screen use {where}. They stay separate human actions. Live execution stays off.",
            ),
            layout.section(
                "Accounts",
                _accounts(accounts),
                "Simulated paper account. Not a blockchain transaction. execution_enabled stays false. Open a name to see its balance. Follow new blocks lives on the paper database. Replay stored blocks lives on the research database.",
            ),
            layout.section(
                "Readiness",
                _readiness(active),
                "Stored heights and configured windows for the database opened above. A missing checkpoint stays empty. This section does not write live_blocks.",
            ),
        ]
    )
    if view_id is None and not accounts:
        parts.insert(0, layout.state_block(200, "no_accounts", "No paper account."))
        parts.append('<p class="muted">No paper account.</p>')
    return status, layout.page("Paper", "".join(parts), active="/btps")


def _account_rows(
    research: Session,
    paper: Session | None,
    research_name: str,
    paper_name: str,
) -> list[tuple[str, str, PaperAccount]]:
    rows = [(STORE_RESEARCH, research_name or STORE_RESEARCH, row) for row in _listed(research)]
    if paper is not None and paper is not research:
        rows.extend((STORE_PAPER, paper_name or STORE_PAPER, row) for row in _listed(paper))
    return rows


def _listed(session: Session) -> list[PaperAccount]:
    return list(session.scalars(select(PaperAccount).order_by(PaperAccount.id).limit(50)).all())


def _accounts(rows: list[tuple[str, str, PaperAccount]]) -> str:
    body = []
    for store, database, row in rows:
        href = f"/btps?account={int(row.id)}&store={store}"
        body.append(
            [
                f'<a href="{href}">{layout.text(row.name)}</a>',
                layout.text(row.mode or ""),
                layout.text(database),
                layout.tao(row.initial_tao_rao),
                layout.text(False),
            ]
        )
    return layout.table(["Account", "Mode", "Database", "Opening TAO", "execution_enabled"], body, numeric={3})


def _detail(session: Session, account: PaperAccount, database: str = "") -> str:
    view = snapshot(session, account.id)
    latest = session.scalars(
        select(PaperSnapshot).where(PaperSnapshot.account_id == account.id).order_by(PaperSnapshot.id.desc())
    ).first()
    points = session.scalars(
        select(PaperSnapshot).where(PaperSnapshot.account_id == account.id).order_by(PaperSnapshot.id)
    ).all()
    worker = session.get(PaperWorker, account.id)
    orders = session.scalars(select(PaperOrder).where(PaperOrder.account_id == account.id).order_by(PaperOrder.id.desc()).limit(50)).all()
    alerts = session.scalars(select(PaperAlert).where(PaperAlert.account_id == account.id).order_by(PaperAlert.id.desc()).limit(20)).all()
    stored = latest.holdings_rao if latest is not None else None
    holdings = stored if isinstance(stored, dict) else {}
    balance = layout.table(
        ["Field", "Value"],
        [
            ["Status", layout.text(None if worker is None else worker.status)],
            ["Cash", layout.tao(view.tao_rao)],
            ["Reserved", layout.tao(view.reserved_rao)],
            ["Available", layout.tao(view.available_rao)],
            ["Equity", layout.tao(None if latest is None else latest.equity_tao_rao)],
            ["Equity basis", layout.text(None if latest is None else latest.valuation_method or "spot")],
            ["Realized PnL", layout.tao(view.realized_tao_rao)],
            ["Unrealized PnL", layout.tao(None)],
            ["Checkpoint", layout.text(None if worker is None else worker.last_signal_id)],
            ["Database", layout.text(database or None)],
            ["Mode", layout.text(account.mode)],
            ["Run", layout.text(account.run_id)],
            ["execution_enabled", layout.text(False)],
        ],
    )
    position_rows = [[layout.text(lifecycle_id), layout.tao(amount)] for lifecycle_id, amount in holdings.items()]
    positions = layout.table(["Lifecycle", "Alpha"], position_rows, numeric={1}) or '<p class="muted">No open position.</p>'
    order_rows = []
    for order in orders:
        fill = session.scalar(select(PaperFill).where(PaperFill.order_id == order.id))
        order_rows.append(
            [
                layout.text(order.status),
                layout.text(order.action),
                layout.text(order.reason),
                layout.tao(order.requested_rao),
                layout.tao(order.permitted_rao),
                layout.tao(None if fill is None else fill.output_rao),
                layout.tao(None if fill is None else fill.fee_rao),
            ]
        )
    curve = _curve(points)
    body = "".join(
        [
            layout.section("Account dashboard", balance + positions, "Cash is the virtual balance. Realized PnL is stored. Unrealized PnL is withheld until a mark is stored."),
            layout.section("Equity", curve, "Stored equity on the latest valuation basis. A missing equity point is not drawn as zero."),
            layout.section(
                "Orders and fills",
                layout.table(["Status", "Action", "Reason", "Requested (TAO)", "Permitted input", "Output", "Fee"],
                             order_rows, numeric={3, 4, 5, 6})
                or '<p class="muted">No orders yet.</p>',
            ),
            layout.section(
                "Alerts",
                layout.table(["Code", "Message"], [[layout.text(row.code), layout.text(row.message)] for row in alerts])
                or '<p class="muted">No alerts.</p>',
            ),
            layout.section(
                "Historical replay",
                _replay_table(session, account.id),
                "A historical run uses the signal's own block. A later quote is not applied back to it. execution_enabled stays false.",
            ),
        ]
    )
    return body


def _settings_form(
    session: Session,
    account_id: int | None,
    form: dict[str, str] | None,
    research_name: str = "",
    paper_name: str = "",
) -> str:
    sizes = [int(size) for size in load_config(require_database=False).quotes.sizes_tao]
    values = dict(form) if form is not None else _stored_fields(session, account_id)
    if form is None and "enforce_reserve" not in values:
        for name in FLAGS:
            values[name] = "on"
        values["max_spot_age_blocks"] = str(MAX_SPOT_AGE_BLOCKS)
    size_value = values.get("order_size_tao", "")
    if not size_value and 1 in sizes:
        size_value = "1"
    options = ['<option value="">Select a quote size</option>']
    for size in sizes:
        selected = " selected" if str(size) == size_value else ""
        options.append(f'<option value="{size}"{selected}>{size} TAO</option>')
    armed = " checked" if values.get("arm") == "on" else ""
    listed = ", ".join(str(size) for size in sizes)
    return (
        '<form class="settings" method="post" action="/paper/settings">'
        '<fieldset id="step-account"><legend>1. Create the account</legend>'
        f'<p class="field-help">Replay stored blocks is saved on {html.escape(research_name or "the research database")}. '
        f'Follow new blocks is saved on {html.escape(paper_name or "the paper database")}. '
        "The mode box starts empty. A save cannot pick replay for you.</p>"
        "<label>Simulation mode"
        + _mode_select(values.get("mode"))
        + '<span class="field-help">Choose one. HISTORICAL_REPLAY reads a stored block range and does not write live_blocks. '
        "REALTIME_PAPER follows fresh finalized blocks on the paper database. Choosing a mode does not arm the worker, set a risk budget, "
        "or approve a strategy. An account already saved as replay stays on the research database.</span></label>"
        "<label>Run identity"
        f'<input name="run_id" required maxlength="100" autocomplete="off" value="{html.escape(values.get("run_id", ""))}">'
        '<span class="field-help">Name of this simulation. It is stored on the account and copied onto later paper orders '
        "with the account id and the mode. A chain address, a secret, or a URL is refused. "
        "The box stays empty until you type one.</span></label>"
        "<label>Account name"
        f'<input name="name" required maxlength="100" autocomplete="off" value="{html.escape(values.get("name", ""))}">'
        '<span class="field-help">Name of this virtual account. It is not a chain address. '
        "The same name with the same opening amount returns the stored account.</span></label>"
        "<label>Opening TAO"
        f'<input name="opening_tao" required inputmode="decimal" autocomplete="off" value="{html.escape(values.get("opening_tao", ""))}">'
        '<span class="field-help">Virtual TAO credited once. 1 TAO is 1,000,000,000 rao, and more than 9 decimal places is refused. '
        "A second amount for the same name is refused, so saving again cannot mint capital. "
        "This is not a wallet deposit, and the field stays empty until you type an amount.</span></label>"
        '<label id="step-size">Fixed BUY / partial exit size'
        f'<select name="order_size_tao">{"".join(options)}</select>'
        f'<span class="field-help">Configured quote sizes: {html.escape(listed)} TAO. Percentage BUYs use their calculated size instead.</span></label>'
        + _capital_fields(values)
        + "</fieldset>"
        '<fieldset id="step-risk"><legend>2. Set risk</legend>'
        "<label>Risk budget"
        f'<input name="risk_budget" inputmode="decimal" autocomplete="off" value="{html.escape(values.get("risk_budget", ""))}">'
        '<span class="field-help">Fraction r in the existing rule floor(equity × r / d) rao. '
        "Example: r = 0.01 and d = 0.05. With 100 TAO of equity, floor(100 × 0.01 / 0.05) = 20 TAO is the largest buy. "
        "Leave this and stop distance blank and every buy is refused with risk_budget_not_configured. "
        "This page does not fill in a budget for you.</span></label>"
        "<label>Stop distance"
        f'<input name="stop_distance" inputmode="decimal" autocomplete="off" value="{html.escape(values.get("stop_distance", ""))}">'
        '<span class="field-help">Fraction d in that same rule. Set both fractions, or leave both blank. '
        "One without the other is refused. Zero and negative values are refused.</span></label>"
        '<label><input type="checkbox" name="approve_capital_risk" value="on">Percentage sizing: approve this risk budget '
        'and stop distance (first use or change)</label>'
        '<input type="hidden" name="policy_form" value="1">'
        + f'<p class="field-help">Policy: {html.escape(values.get("capital_version", POLICY_VERSION))}. '
        'A checked gate requires its input. Percentage BUYs always require a quote, a drawdown check and the protected cash reserve.</p>'
        + "".join(_check(values, name, label, help_text) for name, label, help_text in _POLICY_FIELDS)
        + "<label>Maximum spot age, blocks"
        f'<input name="max_spot_age_blocks" inputmode="numeric" value="{html.escape(values.get("max_spot_age_blocks", ""))}">'
        f'<span class="field-help">A buy is refused with stale_mark when the stored spot is more than this many blocks older than the signal. '
        f"The rule in the code is {MAX_SPOT_AGE_BLOCKS} until you save another whole number. Zero allows only a spot from the signal block.</span></label>"
        "<label>Maximum drawdown, TAO"
        f'<input name="max_drawdown_tao" inputmode="decimal" autocomplete="off" value="{html.escape(values.get("max_drawdown_tao", ""))}">'
        '<span class="field-help">Optional halt. Drawdown is peak equity minus current equity, in rao. '
        "When the drop reaches this amount the buy is refused with drawdown_halt. Leave blank and no amount is configured. "
        "The form does not choose one.</span></label>"
        "<label>Replay start block"
        f'<input name="range_start" inputmode="numeric" autocomplete="off" value="{html.escape(values.get("range_start", ""))}">'
        '<span class="field-help">First block of a historical replay. Leave this and the end block blank to save the account without opening a replay. '
        "The range must already be stored with no gaps. This does not write live_blocks.</span></label>"
        "<label>Replay end block"
        f'<input name="range_end" inputmode="numeric" autocomplete="off" value="{html.escape(values.get("range_end", ""))}">'
        '<span class="field-help">Last block of that replay, inclusive. The mode must be HISTORICAL_REPLAY. '
        "The run is saved paused. Resume it only when you want the clock to walk signals in that range.</span></label>"
        '<p class="field-help">Percentage limits have no approved number until you set them. '
        "A stop distance sizes risk; it does not guarantee the exit price or maximum loss.</p>"
        '<div id="step-arm"></div>'
        "<label>Arm the paper worker"
        f'<span><input type="checkbox" name="arm" value="on"{armed}> Store the worker as running</span>'
        '<span class="field-help">Unchecked saves the settings and leaves the worker paused, so a paper pass posts nothing. '
        "Checked sets the worker to running. Arming does not validate a signal, approve a strategy, or set execution_enabled. "
        "A stopped worker cannot be changed here. Arming also needs the confirmation box.</span></label>"
        '<label><span><input type="checkbox" name="confirm" value="on"> Confirm this arming</span>'
        '<span class="field-help">Required only when the worker is stored as running. A save that leaves the worker paused does not need it.</span></label>'
        "</fieldset>"
        "<fieldset><legend>Fixed</legend>"
        '<ul class="plain">'
        "<li><strong>Mode.</strong> Paper simulation only. A replay range opens a paused historical run. It does not start a real-time paper run.</li>"
        "<li><strong>execution_enabled.</strong> Stays false on the account, the worker, and every order. A posted value is ignored.</li>"
        "<li><strong>Signing and broadcasting.</strong> Stay off. This form does not ask for a key.</li>"
        "<li><strong>Strategy validation.</strong> Stays required. The publisher writes UNVALIDATED. One reviewed signal can be marked VALIDATED separately.</li>"
        "<li><strong>Risk authorization.</strong> Stays required. btrs-policy-v2 default-denies when a required input is missing.</li>"
        "<li><strong>Quotes.</strong> A fill uses a stored quote at the signal block, direction, and size. Chain state is not changed.</li>"
        "</ul></fieldset>"
        '<p><button type="submit">Save paper settings</button></p>'
        "</form>"
    )


def _stored_fields(session: Session, account_id: int | None) -> dict[str, str]:
    if account_id is None:
        return {}
    account = session.get(PaperAccount, account_id)
    if account is None:
        return {}
    worker = session.get(PaperWorker, account.id)
    fields = {
        "name": account.name,
        "opening_tao": format(layout.tao_amount(account.initial_tao_rao), "f"),
        "mode": account.mode or "",
        "run_id": account.run_id or "",
    }
    if worker is None:
        return fields
    requested = layout.tao_amount(worker.requested_rao)
    if requested == requested.to_integral_value():
        fields["order_size_tao"] = str(int(requested))
    if worker.capital_policy is None:
        from app.paper.policy import service_policy

        shown = service_policy(worker)
        fields["sizing_mode"] = "percentage"
        fields["capital_version"] = shown.version
        fields.update({key: str(value) for key, value in shown.capital.document().items()})
        fields["allow_scale_in"] = "on" if shown.capital.allow_scale_in else "off"
        fields["risk_budget"] = format(shown.risk_budget, "f")
        fields["stop_distance"] = format(shown.stop_distance, "f")
    if worker.capital_policy is not None:
        policy = stored_policy(worker)
        fields["sizing_mode"] = "percentage"
        fields["capital_version"] = policy.version
        fields.update({k: str(v) for k, v in policy.capital.document().items()})
        fields["allow_scale_in"] = "on" if policy.capital.allow_scale_in else "off"
    if worker.risk_budget is not None:
        fields["risk_budget"] = format(Decimal(worker.risk_budget), "f")
    if worker.stop_distance is not None:
        fields["stop_distance"] = format(Decimal(worker.stop_distance), "f")
    if worker.status == "running":
        fields["arm"] = "on"
    for name in FLAGS:
        fields[name] = "on" if getattr(worker, name) else "off"
    fields["max_spot_age_blocks"] = str(worker.max_spot_age_blocks)
    if worker.max_drawdown_rao is not None:
        fields["max_drawdown_tao"] = format(layout.tao_amount(worker.max_drawdown_rao), "f")
    replay = session.scalars(
        select(PaperReplayRun).where(PaperReplayRun.account_id == account.id).order_by(PaperReplayRun.updated_at.desc()).limit(1)
    ).first()
    if replay is not None:
        fields["range_start"] = str(replay.range_start)
        fields["range_end"] = str(replay.range_end)
    return fields


def _capital_fields(values: dict[str, str]) -> str:
    from app.paper.policy import CONSERVATIVE_LIMITS

    percentage = values.get("sizing_mode") != "fixed"
    defaults = CONSERVATIVE_LIMITS.document()
    caps = {
        "reserve_fraction": "Protected reserve / opening capital",
        "purchase_fraction": "Purchase target / current equity",
        "max_subnet_share": "Maximum subnet exposure / equity",
        "max_total_share": "Maximum total exposure / equity",
        "max_correlated_share": "Maximum correlation-weighted exposure / equity",
        "max_pool_share": "Maximum BUY / pool TAO reserve",
        "max_price_impact": "Maximum entry price impact",
        "max_drawdown_fraction": "Halt new BUYs at this drawdown from peak equity",
    }
    inputs = "".join(
        f'<label>{label}<input name="{key}" inputmode="decimal" value="{html.escape(values.get(key) or defaults[key])}"></label>'
        for key, label in caps.items()
    )
    return (
        '<label>BUY sizing<select name="sizing_mode">'
        f'<option value="percentage"{" selected" if percentage else ""}>Percentage of equity</option>'
        f'<option value="fixed"{" selected" if not percentage else ""}>Fixed TAO</option></select></label>'
        f'<details{" open" if percentage else ""}><summary>Percentage capital policy</summary>'
        '<p>Set every limit for percentage sizing. Enter fractions: 0.10 means 10%. '
        'The protected reserve stays tied to opening capital. Risk budget and stop distance are entered separately below.</p>'
        + inputs
        + '<label>Maximum simultaneous positions<input name="max_positions" inputmode="numeric" '
        f'value="{html.escape(values.get("max_positions") or str(defaults["max_positions"]))}"></label>'
        '<label>Equity valuation<select name="valuation"><option value="spot">Spot</option>'
        f'<option value="net_liquidation"{" selected" if values.get("valuation") == "net_liquidation" else ""}>'
        'Full-position net liquidation</option></select></label>'
        f'<label><input type="checkbox" name="allow_scale_in" value="on"{" checked" if values.get("allow_scale_in") == "on" else ""}>'
        'Allow adding to held positions</label></details>'
    )


_POLICY_FIELDS = (
    (
        "enforce_reserve",
        "Require pool reserve",
        "Checked: a buy larger than the stored TAO reserve is refused with insufficient_liquidity. Unchecked: that comparison is skipped. The reserve is still not a price.",
    ),
    (
        "require_expiry",
        "Require signal expiry",
        "Checked: a signal with no expiry is refused with missing_expiry. The expiry is the one saved on the signal review, not a default chosen here.",
    ),
    (
        "require_quote",
        "Require a stored quote",
        "Checked: the fill needs a stored quote for the same block, direction, and size. A missing quote is refused with no_quote. The page does not compute a constant-product quote.",
    ),
    (
        "require_regime",
        "Require a regime",
        "Checked: the latest stored btas-regime-v2 label at or before the signal must be bullish, bearish, sideways, high_volatility, or uncertain. Anything else is missing_regime.",
    ),
    (
        "require_correlation",
        "Require correlation",
        "Checked: the decision needs a stored correlation at or before the signal with at least 30 observations and a coefficient between -1 and 1. Fewer observations is missing_correlation.",
    ),
    (
        "require_volatility",
        "Require volatility",
        "Checked: the decision needs at least two adjacent spot returns. Volatility is their sample standard deviation with divisor n - 1, and it is not annualized. Fewer than two returns is missing_volatility.",
    ),
    (
        "require_drawdown",
        "Require drawdown inputs",
        "Checked: equity and peak equity must both be present, and equity cannot exceed the peak. The drop is peak minus equity, in rao. Missing inputs are refused.",
    ),
)


def _check(values: dict[str, str], name: str, label: str, help_text: str) -> str:
    checked = " checked" if values.get(name) == "on" else ""
    return (
        f"<label>{html.escape(label)}"
        f'<span><input type="checkbox" name="{name}" value="on"{checked}> Required</span>'
        f'<span class="field-help">{html.escape(help_text)}</span></label>'
    )


def _replay_table(session: Session, account_id: int) -> str:
    rows = session.scalars(
        select(PaperReplayRun).where(PaperReplayRun.account_id == account_id).order_by(PaperReplayRun.updated_at.desc()).limit(20)
    ).all()
    body = [
        [
            layout.text(row.run_id),
            layout.text(row.status),
            layout.text(f"{row.range_start}–{row.range_end}"),
            layout.text(row.last_block),
            layout.text(row.decoder_id),
            layout.text(row.simulator_version),
            layout.text(False),
        ]
        for row in rows
    ]
    return layout.table(
        ["Run", "Status", "Range", "Clock", "Decoder", "Simulator", "execution_enabled"],
        body,
        numeric={3},
    ) or '<p class="muted">No historical replay.</p>'


FORM_HINTS = {
    "confirm": (
        "Check the confirmation box",
        "Approve, validate, reject, revoke, and arm all need that box on the same form.",
        "#step-approve",
    ),
    "expiry": (
        "Choose an expiry in the future",
        "Use 1 hour or 24 hours, or type a later date. A date that is not understood is refused.",
        "#step-signals",
    ),
    "evidence": (
        "Write what you reviewed",
        "Evidence cannot be blank and cannot be a web address.",
        "#step-approve",
    ),
    "version_id": (
        "Pick a strategy version",
        "Choose one from the list in step 3.",
        "#step-approve",
    ),
    "signal_id": (
        "Select a BUY signal",
        "Tick at least one row in step 4, or type one signal id.",
        "#step-signals",
    ),
    "unapproved_strategy": (
        "That strategy version is not approved yet",
        "Approve it in step 3, then validate its signals.",
        "#step-approve",
    ),
    "role": (
        "This action needs an admin sign-in",
        "Sign in as an admin, then try again.",
        "/login",
    ),
    "reviewer": (
        "The signed-in name is blank",
        "Sign in again. The form does not take a typed reviewer name.",
        "/login",
    ),
    "mode": (
        "Choose a simulation mode",
        "The list starts empty. Replay stored blocks saves on the research database. Follow new blocks saves on the paper database.",
        "#step-account",
    ),
    "store": (
        "Open the account on its own database",
        "Follow new blocks uses the paper database. Replay stored blocks uses the research database.",
        "#step-account",
    ),
    "run_id": (
        "Type a run name",
        "Use a short name. A chain address or a web address is refused.",
        "#step-account",
    ),
    "wallet": (
        "That name looks like a wallet address",
        "Use a plain account name. This is not a chain account.",
        "#step-account",
    ),
    "not_approved": (
        "That version is not approved",
        "Revoke applies only to a version that is already approved.",
        "#step-approve",
    ),
    "already_validated": (
        "That signal is already validated with a different expiry",
        "Leave it, or revoke it before you set a new expiry.",
        "#step-signals",
    ),
    "missing_version": (
        "That version is not stored",
        "Pick a version from the list.",
        "#step-approve",
    ),
    "action": (
        "That button is not a review action",
        "Use Approve, Validate selected, Request review, Reject, or Revoke.",
        "#step-approve",
    ),
    "not_pending": (
        "That signal is not waiting for review",
        "Request review first, or validate it directly from the table.",
        "#step-signals",
    ),
    "not_validated": (
        "That signal is not validated",
        "Revoke applies only after a signal has been validated.",
        "#step-signals",
    ),
}


def plain_error(code: str) -> tuple[str, str, str] | None:
    """A short code becomes a sentence, the next action, and the step that fixes it."""
    return FORM_HINTS.get(code)


def _notice(error: str) -> str:
    known = plain_error(error)
    if known is None:
        return layout.state_block(400, "invalid_argument", error)
    title, action, href = known
    return (
        layout.state_block(400, error, f"{title}. {action}")
        + f'<p><a href="{html.escape(href)}">Open this step</a></p>'
    )


BLOCKERS = {
    "no_ingestion": (
        "No chain data is stored yet",
        "Wait until the collector has written a checkpoint, then look at Readiness.",
        "/readiness",
    ),
    "short_history": (
        "There is not enough history yet",
        "A window on the Readiness table is still short. Collect more blocks before arming.",
        "/readiness",
    ),
    "no_strategy_approval": (
        "No strategy version is approved",
        "Open step 3, pick a version, write what you reviewed, and confirm.",
        "#step-approve",
    ),
    "unarmed": (
        "The paper worker is not running",
        "Finish the account and risk steps, then arm the worker in step 5 and confirm.",
        "#step-arm",
    ),
}


def _guide(session: Session, account_id: int | None) -> str:
    account = None if account_id is None else session.get(PaperAccount, account_id)
    if account is None and account_id is None:
        account = session.scalars(select(PaperAccount).order_by(PaperAccount.id).limit(1)).first()
    worker = None if account is None else session.get(PaperWorker, account.id)
    risk_done = worker is not None and worker.risk_budget is not None and worker.stop_distance is not None
    approved = session.scalar(select(func.count()).select_from(StrategyReview).where(StrategyReview.status == "APPROVED")) or 0
    validated = session.scalar(
        select(func.count()).select_from(StrategySignal).where(
            StrategySignal.action == "BUY",
            StrategySignal.validation_status == "VALIDATED",
        )
    ) or 0
    armed = worker is not None and worker.status == "running"
    steps = (
        (account is not None, "Create the account", "Name it, choose replay, and set the opening TAO.", "#step-account"),
        (risk_done, "Set risk", "Enter r and d together. The example is 0.01 and 0.05.", "#step-risk"),
        (bool(approved), "Approve a strategy", "Pick a version, write the evidence, and confirm.", "#step-approve"),
        (bool(validated), "Validate BUY signals", f"{validated} validated so far. Each one still needs your confirmation.", "#step-signals"),
        (armed, "Arm and run", "Check Arm and Confirm. Live execution stays off.", "#step-arm"),
    )
    next_open = next((index for index, (done, *_rest) in enumerate(steps, start=1) if not done), None)
    items = []
    for index, (done, title, detail, href) in enumerate(steps, start=1):
        mark = "done" if done else ("next" if index == next_open else "")
        state = "Done" if done else ("Do this next" if index == next_open else "Later")
        items.append(
            "<li>"
            f'<span class="n {mark}">{index}</span>'
            f'<div><a href="{href}">{html.escape(title)}</a> '
            f'<span class="badge{" ok" if done else ""}">{state}</span>'
            f"<p class=\"muted\">{html.escape(detail)}</p></div></li>"
        )
    return '<ol class="steps">' + "".join(items) + "</ol>"


def _blocker_list(status: str, reasons: tuple[str, ...]) -> str:
    if not reasons:
        return '<p><span class="badge ok">Ready</span> The stored checks for a paper run are present. Live execution stays off.</p>'
    rows = []
    for code in reasons:
        title, action, href = BLOCKERS.get(code, (code, "See the control table below.", "#step-account"))
        rows.append(
            "<li>"
            f"<strong>{html.escape(title)}</strong> "
            f'<span class="badge">{html.escape(code)}</span>'
            f"<p>{html.escape(action)} <a href=\"{html.escape(href)}\">Open this step</a></p></li>"
        )
    label = "Not ready" if status == "BLOCKED" else status
    return f'<p><span class="badge warn">{html.escape(label)}</span> Status {html.escape(status)}.</p><ul class="blockers">{"".join(rows)}</ul>'


def _version_select(session: Session) -> str:
    rows = session.execute(
        select(StrategyVersion.id, StrategyVersion.strategy_id, StrategyVersion.version)
        .order_by(StrategyVersion.id.desc())
        .limit(100)
    ).all()
    options = ['<option value="">Choose a stored version</option>']
    for row in rows:
        label = f"{row.strategy_id} {row.version} (id {row.id})"
        options.append(f'<option value="{int(row.id)}">{html.escape(label)}</option>')
    return (
        f'<select name="version_id">{"".join(options)}</select>'
        if rows
        else '<input name="version_id" inputmode="numeric" autocomplete="off">'
    )


def _mode_select(current: str | None) -> str:
    """No mode is selected until the stored account or the submitted form has one."""
    choice = current or ""
    return (
        '<select name="mode" required>'
        f'<option value=""{_selected(choice, "")}>Choose a mode</option>'
        f'<option value="HISTORICAL_REPLAY"{_selected(choice, "HISTORICAL_REPLAY")}>Replay stored blocks</option>'
        f'<option value="REALTIME_PAPER"{_selected(choice, "REALTIME_PAPER")}>Follow new blocks</option>'
        "</select>"
    )


def _signal_table(
    session: Session,
    strategy: str | None = None,
    netuid: int | None = None,
    account_id: int | None = None,
    store: str = STORE_RESEARCH,
) -> tuple[str, str]:
    query = (
        select(StrategySignal, StrategyVersion.strategy_id)
        .join(StrategyVersion, StrategyVersion.id == StrategySignal.version_id)
        .where(StrategySignal.action == "BUY", StrategySignal.validation_status == "UNVALIDATED")
        .order_by(StrategySignal.as_of_block.desc())
        .limit(100)
    )
    if strategy:
        query = query.where(StrategyVersion.strategy_id == strategy)
    if netuid is not None:
        query = query.where(StrategySignal.netuid == netuid)
    found = session.execute(query).all()
    strategies = session.scalars(select(Strategy.id).order_by(Strategy.id).limit(50)).all()
    strategy_options = ['<option value="">Any strategy</option>']
    for name in strategies:
        selected = " selected" if name == strategy else ""
        strategy_options.append(f'<option value="{html.escape(str(name))}"{selected}>{html.escape(str(name))}</option>')
    body = []
    for signal, strategy_id in found:
        body.append(
            [
                f'<input type="checkbox" name="signal_id" value="{html.escape(signal.signal_id)}">',
                layout.text(strategy_id),
                layout.text(signal.netuid),
                layout.text(signal.as_of_block),
                layout.text(signal.validation_status),
                layout.text(signal.signal_id),
            ]
        )
    table = layout.table(["Select", "Strategy", "Subnet", "Block", "Status", "Signal"], body, numeric={3}) or '<p class="muted">No unvalidated BUY signals.</p>'
    filters = (
        '<form class="filters" method="get" action="/btps">'
        + _hidden_store(store)
        + (f'<input type="hidden" name="account" value="{int(account_id)}">' if account_id is not None else "")
        +
        f'<label>Strategy <select name="strategy">{"".join(strategy_options)}</select></label>'
        f'<label>Subnet <input name="netuid" inputmode="numeric" value="{"" if netuid is None else int(netuid)}"></label>'
        '<button type="submit">Filter signals</button></form>'
    )
    return filters, table


def _setup_section(session: Session, account_id: int | None) -> str:
    return layout.section(
        "Setup",
        _guide(session, account_id),
        "Work the steps in order. A checked box is a human action. Nothing on this page turns on live execution.",
    )


def _blocker_section(session: Session) -> str:
    status, reasons = operational_status(session)
    body = _blocker_list(status, reasons)
    return body + "<details><summary>What each control is allowed to do</summary>" + _transition_table() + "</details>"


def _review_form(
    session: Session,
    account_id: int | None = None,
    strategy: str | None = None,
    netuid: int | None = None,
    store: str = STORE_RESEARCH,
) -> str:
    actor = CURRENT.get()
    name = "" if actor is None else actor.username
    account = "" if account_id is None else str(account_id)
    filters, signals = _signal_table(session, strategy, netuid, account_id, store)
    return filters + (
        '<form class="settings wide" method="post" action="/paper/review">'
        + _hidden_store(store)
        + f'<input type="hidden" name="account" value="{html.escape(account)}">'
        '<fieldset id="step-approve"><legend>3. Approve a strategy</legend>'
        f"<label>Strategy version {_version_select(session)}"
        '<span class="field-help">The list shows stored versions, newest first. If none are stored, type the version id. '
        "Blank evidence is refused. Approving records a human review and leaves the strategy row UNVALIDATED. "
        "A repeat returns that review.</span></label>"
        f'<p>Reviewer {html.escape(name) or "not signed in"}. The form does not accept a different name.</p>'
        '<label>Evidence <input name="evidence" maxlength="500" autocomplete="off">'
        '<span class="field-help">What you reviewed, in your own words. A URL is refused. This form does not invent a backtest result.</span></label>'
        '<p><button name="action" value="approve">Approve version</button> '
        '<button name="action" value="revoke_strategy">Revoke version</button></p>'
        "</fieldset>"
        '<fieldset id="step-signals"><legend>4. Validate BUY signals</legend>'
        + signals
        + '<label>Expiry preset <select name="expiry_preset">'
        '<option value="24h" selected>24 hours from now</option>'
        '<option value="1h">1 hour from now</option>'
        '<option value="">Use the date box instead</option>'
        "</select>"
        '<span class="field-help">Used when the date box is empty. 24 hours is the starting choice. The time must be later than this review. '
        "Each selected signal is validated on its own, with this same expiry. "
        "If one of them cannot be validated, none of the selected ones are saved.</span></label>"
        '<label>Custom expiry <input name="expires_at" type="datetime-local">'
        '<span class="field-help">Optional. If you fill this in, it is used instead of the preset.</span></label>'
        '<label>One signal id <input name="signal_id" maxlength="200" autocomplete="off">'
        '<span class="field-help">Use this only when the signal is not in the table. There is no approve-all action.</span></label>'
        '<label><span><input type="checkbox" name="confirm" value="on"> Confirm this review</span>'
        '<span class="field-help">Required for approve, revoke, validate, reject, and revoke signal. Request review does not need it. '
        "Checking this box is the human confirmation for every signal you selected.</span></label>"
        '<p><button name="action" value="validate">Validate selected</button> '
        '<button name="action" value="request">Request review</button> '
        '<button name="action" value="reject">Reject</button> '
        '<button name="action" value="revoke_signal">Revoke signal</button></p>'
        "</fieldset></form>"
    )


def _transition_table() -> str:
    rows = [
        [
            layout.text(row.control),
            layout.text(row.entity),
            layout.text(row.allowed),
            layout.text(row.effect),
            layout.text(row.refusal),
        ]
        for row in TRANSITIONS
    ]
    return layout.table(["Control", "Entity", "Allowed state", "Effect", "Refusal"], rows)


def _readiness(session: Session) -> str:
    report = survey(session)
    marks = layout.table(
        ["Checkpoint", "Block"],
        [
            ["Highest stored", layout.number(report.highest_stored)],
            ["Verified prefix", layout.number(report.verified_prefix_end)],
            ["Ingestion", layout.number(report.ingestion_block)],
            ["Paper replay", layout.number(report.replay_block)],
            ["Analytics", layout.number(report.analytics_block)],
            ["Strategy", layout.number(report.strategy_block)],
        ],
        numeric={1},
    )
    features = layout.table(
        ["Window", "Required", "Stored", "Result"],
        [
            [
                layout.text(feature.name),
                layout.text(feature.required if feature.required is not None else feature.unit),
                layout.text(feature.stored),
                layout.text(feature.reason),
            ]
            for feature in report.features
        ],
        numeric={1, 2},
    )
    spans = ", ".join(f"{start}–{end}" for start, end in report.ranges) or "none"
    return marks + features + f'<p class="field-help">Contiguous stored ranges: {html.escape(spans)}. Regime counts its lookback once for the current window and again for each volatility baseline window, then adds the base bucket. Scoring uses that same depth because it reads the regime. Correlation windows stay separate. Indicators have no configured lookback. A return is the stored spot change against the previous adjacent block. Fewer than 2 returns leaves volatility missing. The reserve is not used as the price.</p>'


def _hidden_store(store: str) -> str:
    safe = store if store in {STORE_RESEARCH, STORE_PAPER} else STORE_RESEARCH
    return f'<input type="hidden" name="store" value="{safe}">'


def _selected(current: str | None, choice: str) -> str:
    return " selected" if current == choice else ""


def _curve(points: list[PaperSnapshot]) -> str:
    basis = (points[-1].valuation_method or "spot") if points else "spot"
    observed = [point.equity_tao_rao if (point.valuation_method or "spot") == basis else None for point in points]
    if sum(point is not None for point in observed) < 2:
        return '<p class="muted">No stored equity curve.</p>'
    return layout.series_svg(observed)
