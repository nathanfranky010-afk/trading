"""Read-only BTSS page. The only control is a GET filter. There is no order control."""

from __future__ import annotations

import html
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.api.btss_read import checkpoint, history, signals, strategies, utc_text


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
        return 503, _document("<p>not_ready. No strategy checkpoint.</p>")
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
    parts = [
        "<p>Research signals. Not trading instructions. execution_enabled is false.</p>",
        f"<p>Checkpoint watermark {html.escape(str(current.watermark_block))} at {html.escape(utc_text(current.updated_at))}.</p>",
        _filters(lifecycle_id, action, strategy_id, status),
        _registry(registry),
        _signal_table(session, rows),
    ]
    if nxt is not None:
        parts.append(f'<p><a href="/btss?cursor={html.escape(nxt)}">Next page</a></p>')
    return 200, _document("".join(parts))


def _filters(lifecycle_id: int | None, action: str | None, strategy_id: str | None, status: str | None) -> str:
    return (
        '<form method="get" action="/btss">'
        f'<label>Lifecycle <input name="lifecycle_id" value="{html.escape(str(lifecycle_id or ""))}"></label>'
        f'<label>Action <input name="action" value="{html.escape(action or "")}"></label>'
        f'<label>Strategy <input name="strategy" value="{html.escape(strategy_id or "")}"></label>'
        f'<label>Status <input name="status" value="{html.escape(status or "")}"></label>'
        '<button type="submit">Apply filters</button>'
        "</form>"
    )


def _registry(rows: list[Any]) -> str:
    if not rows:
        return "<h2>Strategies</h2><p>No strategies for this checkpoint.</p>"
    body = "".join(
        "<tr>"
        f"<td>{html.escape(row.id)}</td>"
        f"<td>{html.escape(row.status)}</td>"
        f"<td>{html.escape(row.validation_status)}</td>"
        "</tr>"
        for row in rows
    )
    return "<h2>Strategies</h2><table><tr><th>Id</th><th>Status</th><th>Validation</th></tr>" + body + "</table>"


def _signal_table(session: Session, rows: list[Any]) -> str:
    if not rows:
        return "<h2>Signals</h2><p>No signals for this filter.</p>"
    body = []
    for row in rows:
        changes = history(session, row.signal_id) or []
        state = changes[-1].state if changes else "withheld"
        body.append(
            "<tr>"
            f"<td>{html.escape(row.signal_id)}</td>"
            f"<td>{html.escape(row.action)}</td>"
            f"<td>{html.escape(row.validation_status)}</td>"
            f"<td>{html.escape(state)}</td>"
            f"<td>{html.escape(utc_text(row.as_of))}</td>"
            f"<td>{_rao(row.reference_price_rao)}</td>"
            f"<td>{_rao(row.entry_quote_rao)}</td>"
            f"<td>{html.escape(str(row.execution_enabled))}</td>"
            "</tr>"
        )
    return (
        "<h2>Signals</h2><table><tr><th>Id</th><th>Action</th><th>Validation</th><th>History</th>"
        "<th>As of</th><th>Reference price</th><th>Entry quote</th><th>execution_enabled</th></tr>"
        + "".join(body)
        + "</table>"
    )


def _rao(value: Decimal | None) -> str:
    if value is None:
        return "withheld"
    return html.escape(str(value))


def _document(body: str) -> str:
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"color-scheme\" content=\"light\"><title>BTSS</title>"
        "<style>body{background:#fff;color:#111;font-family:sans-serif;margin:1.5rem}</style></head>"
        "<body><h1>BTSS signals</h1>"
        + body
        + "</body></html>"
    )
