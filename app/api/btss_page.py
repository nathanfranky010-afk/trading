"""Read-only BTSS page. The only control is a GET filter. There is no order control."""

from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.btss_read import STATUSES, checkpoint, history, signals, strategies
from app.api.dashboard import _names, _picker
from app.api.layout import badge, number, page, section, short, state_block, table, tao, text, when
from app.database.models.btss import StrategySignal, StrategyVersion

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
) -> tuple[int, str]:
    current = checkpoint(session)
    if current is None:
        return 503, _document(state_block(503, "not_ready", "No strategy checkpoint."))
    rows, nxt = signals(
        session,
        lifecycle_id=lifecycle_id,
        action=action,
        strategy_id=strategy_id,
        status=status,
        as_of_from=None,
        cursor=cursor,
        limit=limit,
    )
    registry = strategies(session)
    owners = {row.id: row.strategy_id for row in session.scalars(select(StrategyVersion))}
    names = _names(session)
    filters = {"lifecycle_id": lifecycle_id, "action": action, "strategy": strategy_id, "status": status, "limit": limit}
    summary = (
        '<section><div class="summary">'
        f'<div class="stat"><b>{number(current.watermark_block)}</b><span>Strategy watermark block</span></div>'
        f'<div class="stat"><b>{when(current.updated_at)}</b><span>Updated</span></div>'
        f'<div class="stat"><b>{len(registry)}</b><span>Strategies</span></div>'
        "</div>"
        '<p class="note">execution_enabled is false on every signal. Scores are not probabilities.</p>'
        f"{_registry(registry)}</section>"
    )
    parts = [
        summary,
        _filters(session, lifecycle_id, action, strategy_id, status, registry),
        _chips(session, filters, owners),
        _signal_table(session, rows, owners, names),
    ]
    if nxt is not None:
        parts.append(f'<p><a href="/btss?{html.escape(_query(filters, cursor=nxt))}">Next page</a></p>')
    return 200, _document("".join(parts))


def _filters(
    session: Session,
    lifecycle_id: int | None,
    action: str | None,
    strategy_id: str | None,
    status: str | None,
    registry: list[Any],
) -> str:
    return (
        '<form class="filters" method="get" action="/btss">'
        f"<label>Subnet {_picker(session, lifecycle_id)}</label>"
        f'<label>Action {_select("action", action, ["", *ACTION_ORDER], "Any action")}</label>'
        f'<label>Strategy {_select("strategy", strategy_id, ["", *(row.id for row in registry)], "Any strategy")}</label>'
        f'<label>Validation {_select("status", status, ["", *sorted(STATUSES)], "Any")}</label>'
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


def _chips(session: Session, filters: dict[str, Any], owners: dict[int, str]) -> str:
    base = select(func.count()).select_from(StrategySignal)
    if filters["lifecycle_id"] is not None:
        base = base.where(StrategySignal.lifecycle_id == filters["lifecycle_id"])
    if filters["status"] is not None:
        base = base.where(StrategySignal.validation_status == filters["status"])
    if filters["strategy"] is not None:
        base = base.where(StrategySignal.version_id.in_([key for key, owner in owners.items() if owner == filters["strategy"]]))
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


def _signal_table(session: Session, rows: list[Any], owners: dict[int, str], names: dict[int, str]) -> str:
    if not rows:
        return section("Signals", '<p class="muted">No signals for this filter.</p>')
    body = []
    for row in rows:
        changes = history(session, row.signal_id) or []
        state = changes[-1].state if changes else None
        reasons = ", ".join(row.reasons or [])
        body.append(
            [
                when(row.as_of),
                html.escape(names.get(row.lifecycle_id, f"netuid {row.netuid}")),
                html.escape(owners.get(row.version_id, str(row.version_id))),
                badge(row.action, ACTION_TONES.get(row.action, "")),
                text(row.signal_score),
                html.escape(row.validation_status),
                text(state),
                tao(row.reference_price_rao),
                f'<span class="note">{html.escape(reasons)}</span>' if reasons else "",
                short(row.signal_id, 4),
            ]
        )
    return section(
        "Signals",
        table(
            ["As of", "Subnet", "Strategy", "Action", "Score", "Validation", "History", "Reference price (TAO)", "Reasons", "Id"],
            body,
            numeric={4, 7},
        ),
    )


def _document(body: str) -> str:
    return page("Signals", body, active="/btss")
