"""Read-only BTSS page. The only control is a GET filter. There is no order control."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.btss_read import STATUSES, checkpoint, coverage, history, signal_groups, signals, strategies
from app.api.data_source import source_line
from app.api.btss_states import STATE_LABELS, STATE_ORDER, classify, first_reason
from app.api.dashboard import _names, _picker
from app.api.layout import badge, number, page, section, short, state_block, table, tao, text, when, withheld
from app.database.models.btss import SignalFactor, StrategyRun, StrategySignal, StrategyVersion

ACTION_ORDER = ("BUY", "HOLD", "REDUCE", "SELL", "NO_SIGNAL", "BLOCKED")
ACTION_TONES = {"BUY": "ok", "SELL": "bad", "REDUCE": "warn", "BLOCKED": "warn"}


def render_btss(
    session: Session,
    *,
    lifecycle_id: int | None,
    action: str | None,
    strategy_id: str | None,
    status: str | None,
    cursor: str | None,
    limit: int,
    as_of_from: datetime | None = None,
    as_of_to: datetime | None = None,
) -> tuple[int, str]:
    banner = source_line(session, kind="live")

    def _document(body: str) -> str:
        return page("Signals", banner + body, active="/btss")

    current = checkpoint(session)
    if current is None:
        return 503, _document(state_block(503, "not_ready", "No strategy checkpoint."))
    rows, nxt = signals(
        session,
        lifecycle_id=lifecycle_id,
        action=action,
        strategy_id=strategy_id,
        status=status,
        as_of_from=as_of_from,
        as_of_to=as_of_to,
        cursor=cursor,
        limit=limit,
    )
    registry = strategies(session)
    version_rows = list(session.scalars(select(StrategyVersion)))
    versions = {row.id: row for row in version_rows}
    names = _names(session)
    filters = {
        "lifecycle_id": lifecycle_id,
        "action": action,
        "strategy": strategy_id,
        "status": status,
        "from": None if as_of_from is None else as_of_from.isoformat(),
        "to": None if as_of_to is None else as_of_to.isoformat(),
        "limit": limit,
    }
    groups = signal_groups(
        session,
        lifecycle_id=lifecycle_id,
        strategy_id=strategy_id,
        status=status,
        as_of_from=as_of_from,
        as_of_to=as_of_to,
    )
    parts = [
        _summary(current, registry, coverage(session), groups),
        _filters(session, lifecycle_id, action, strategy_id, status, as_of_from, as_of_to, registry),
        _chips(session, filters, versions),
        _signal_table(session, rows, versions, names),
    ]
    if nxt is not None:
        parts.append(f'<p><a href="/btss?{html.escape(_query(filters, cursor=nxt))}">Next page</a></p>')
    return 200, _document("".join(parts))


def _summary(current, registry, bounds: dict[str, Any], groups: list[tuple[str, list[str] | None, int]]) -> str:
    live = bounds["live_block"]
    lag = None if live is None else live - current.watermark_block
    counts = {state: 0 for state in STATE_ORDER}
    for action, reasons, count in groups:
        counts[classify(action, first_reason(reasons))] += count
    stats = (
        '<div class="summary">'
        f'<div class="stat"><b>{number(current.watermark_block)}</b><span>Strategy watermark block</span></div>'
        f'<div class="stat"><b>{when(current.updated_at)}</b><span>Checkpoint updated</span></div>'
        f'<div class="stat"><b>{number(live)}</b><span>live_blocks</span></div>'
        f'<div class="stat"><b>{number(lag)}</b><span>Blocks after the watermark</span></div>'
        f'<div class="stat"><b>{number(bounds["candle_block"])}</b><span>Candle checkpoint</span></div>'
        f'<div class="stat"><b>{number(bounds["flow_block"])}</b><span>Flow checkpoint</span></div>'
        f'<div class="stat"><b>{number(bounds["whale_block"])}</b><span>Whale checkpoint</span></div>'
        "</div>"
    )
    state_rows = [
        [html.escape(STATE_LABELS[state]), f"{counts[state]:,}"]
        for state in STATE_ORDER
        if counts[state]
    ]
    stored = {row.id for row in registry}
    notes = [
        "Every stored signal is unvalidated research. execution_enabled is false. A score is not a probability and not an execution instruction."
    ]
    if "liquidity" not in stored:
        notes.append("liquidity has no stored strategy row, so this page has no liquidity signal.")
    if bounds["health_error"]:
        notes.append(f"Latest strategy health error: {bounds['health_error']}.")
    elif bounds["health_at"] is not None:
        notes.append("The latest strategy health row has no error.")
    else:
        notes.append("No strategy health row is stored.")
    if lag is not None and lag > 0:
        notes.append(
            f"Evaluation ends at block {current.watermark_block}. live_blocks is {live}. "
            "The later blocks are not part of this evaluation."
        )
    body = stats + "".join(f'<p class="note">{html.escape(note)}</p>' for note in notes)
    if state_rows:
        body += table(["State", "Stored signals"], state_rows, numeric={1})
    return f"<section><h2>Coverage</h2>{body}</section>" + _registry(registry)


def _filters(
    session: Session,
    lifecycle_id: int | None,
    action: str | None,
    strategy_id: str | None,
    status: str | None,
    as_of_from: datetime | None,
    as_of_to: datetime | None,
    registry: list[Any],
) -> str:
    start = "" if as_of_from is None else as_of_from.isoformat()
    end = "" if as_of_to is None else as_of_to.isoformat()
    return (
        '<form class="filters" method="get" action="/btss">'
        f"<label>Subnet {_picker(session, lifecycle_id)}</label>"
        f'<label>Action {_select("action", action, ["", *ACTION_ORDER], "Any action")}</label>'
        f'<label>Strategy {_select("strategy", strategy_id, ["", *(row.id for row in registry)], "Any strategy")}</label>'
        f'<label>Validation {_select("status", status, ["", *sorted(STATUSES)], "Any")}</label>'
        f'<label>From (UTC)<input name="from" value="{html.escape(start)}" placeholder="2026-11-21T00:00:00+00:00"></label>'
        f'<label>To (UTC)<input name="to" value="{html.escape(end)}" placeholder="2026-11-21T00:00:00+00:00"></label>'
        '<button type="submit">Apply</button>'
        "</form>"
    )


def _select(name: str, chosen: str | None, values: list[str], blank: str) -> str:
    options = "".join(
        f'<option value="{html.escape(value)}"{" selected" if value == (chosen or "") else ""}>'
        f"{html.escape(value or blank)}</option>"
        for value in values
    )
    return f'<select name="{name}">{options}</select>'


def _chips(session: Session, filters: dict[str, Any], versions: dict[int, StrategyVersion]) -> str:
    base = select(func.count()).select_from(StrategySignal)
    if filters["lifecycle_id"] is not None:
        base = base.where(StrategySignal.lifecycle_id == filters["lifecycle_id"])
    if filters["status"] is not None:
        base = base.where(StrategySignal.validation_status == filters["status"])
    if filters["strategy"] is not None:
        version_ids = [key for key, row in versions.items() if row.strategy_id == filters["strategy"]]
        if version_ids:
            base = base.where(StrategySignal.version_id.in_(version_ids))
        else:
            base = base.where(StrategySignal.signal_id.is_(None))
    if filters["from"] is not None:
        base = base.where(StrategySignal.as_of >= datetime.fromisoformat(filters["from"]))
    if filters["to"] is not None:
        base = base.where(StrategySignal.as_of <= datetime.fromisoformat(filters["to"]))
    total = session.scalars(base).one()
    links = [
        f'<a href="/btss?{html.escape(_query(filters, action=None))}"{_active(filters["action"] is None)}>All {total:,}</a>'
    ]
    for action in ACTION_ORDER:
        count = session.scalars(base.where(StrategySignal.action == action)).one()
        if count:
            links.append(
                f'<a href="/btss?{html.escape(_query(filters, action=action))}"{_active(filters["action"] == action)}>'
                f"{action} {count:,}</a>"
            )
    return f'<div class="chips">{"".join(links)}</div>'


def _active(on: bool) -> str:
    return ' class="active"' if on else ""


def _query(filters: dict[str, Any], **changes: Any) -> str:
    merged = {**filters, **changes}
    return urlencode({key: value for key, value in merged.items() if value is not None})


def _registry(rows: list[Any]) -> str:
    if not rows:
        return "<p>No strategies for this checkpoint.</p>"
    return (
        f"<details><summary>Strategies ({len(rows)})</summary>"
        + table(
            ["Id", "Status", "Validation"],
            [[html.escape(row.id), html.escape(row.status), html.escape(row.validation_status)] for row in rows],
        )
        + "</details>"
    )


def _signal_table(session: Session, rows: list[Any], versions: dict[int, StrategyVersion], names: dict[int, str]) -> str:
    if not rows:
        return section("Signals", '<p class="muted">No signals for this filter.</p>')
    ids = [row.signal_id for row in rows]
    run_ids = {row.run_id for row in rows}
    runs = {row.id: row for row in session.scalars(select(StrategyRun).where(StrategyRun.id.in_(run_ids)))}
    factors: dict[str, list[SignalFactor]] = {}
    for factor in session.scalars(select(SignalFactor).where(SignalFactor.signal_id.in_(ids)).order_by(SignalFactor.name)):
        factors.setdefault(factor.signal_id, []).append(factor)
    body = []
    for row in rows:
        changes = history(session, row.signal_id) or []
        state = changes[-1].state if changes else None
        version = versions.get(row.version_id)
        strategy = version.strategy_id if version is not None else str(row.version_id)
        version_name = version.version if version is not None else None
        body.append(
            [
                when(row.as_of),
                when(None if row.run_id not in runs else runs[row.run_id].evaluated_at),
                (
                    f"{html.escape(names.get(row.lifecycle_id, f'netuid {row.netuid}'))}"
                    f'<br><span class="note">netuid {row.netuid} · lifecycle {row.lifecycle_id}</span>'
                ),
                (
                    f"{html.escape(strategy)}<br><span class=\"note\">version {html.escape(version_name or 'withheld')}"
                    f"{'' if version is None else ' · ' + short(version.config_hash)}</span>"
                ),
                badge(row.action, ACTION_TONES.get(row.action, "")),
                text(row.signal_score),
                html.escape(row.validation_status),
                text(row.data_quality),
                text(state),
                tao(row.reference_price_rao),
                when(row.expires_at),
                _evidence(factors.get(row.signal_id, ())),
                f'<span class="note">{html.escape(", ".join(row.reasons or []))}</span>' if row.reasons else withheld(),
                short(row.signal_id, 4),
            ]
        )
    return section(
        "Signals",
        table(
            [
                "Signal time (UTC)",
                "Evaluated (UTC)",
                "Subnet",
                "Strategy",
                "Action",
                "Score",
                "Validation",
                "Data quality",
                "History",
                "Reference price (TAO)",
                "Expires (UTC)",
                "Evidence",
                "Reasons",
                "Id",
            ],
            body,
            numeric={5, 9},
            scroll=True,
        ),
    )


def _evidence(factors: tuple[SignalFactor, ...] | list[SignalFactor]) -> str:
    if not factors:
        return withheld()
    parts = []
    for factor in factors:
        value = "withheld" if factor.value is None else str(factor.value)
        parts.append(f"{html.escape(factor.name)}={html.escape(value)}")
    return '<span class="note">' + "<br>".join(parts) + "</span>"


def _document(body: str) -> str:
    return page("Signals", body, active="/btss")
