"""Read-only risk decisions. The page does not record a decision or submit a transaction."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import layout
from app.database.models.btrs import RiskDecision, RiskViolation

VERDICTS = frozenset({"APPROVE", "REDUCE", "REJECT"})


def render_btrs(session: Session, *, decision_id: str | None, verdict: str | None) -> tuple[int, str]:
    statement = select(RiskDecision).order_by(RiskDecision.id.desc()).limit(50)
    if verdict is not None:
        statement = statement.where(RiskDecision.verdict == verdict)
    rows = session.scalars(statement).all()
    parts = [
        layout.section(
            "Decisions",
            _filters(verdict) + _table(rows),
            "A stored decision is not a trading instruction. execution_enabled stays false.",
        )
    ]
    if decision_id is None and not rows and verdict is None:
        parts.insert(0, layout.state_block(200, "no_decisions", "No stored decisions."))
        parts.append('<p class="muted">No stored decisions.</p>')
    chosen = None
    if decision_id is not None:
        chosen = session.scalar(select(RiskDecision).where(RiskDecision.decision_id == decision_id))
        if chosen is None:
            parts.insert(0, layout.state_block(404, "not_found", "Decision was not found."))
            return 404, layout.page("Risk", "".join(parts), active="/btrs")
        violations = session.scalars(
            select(RiskViolation).where(RiskViolation.decision_row_id == chosen.id).order_by(RiskViolation.id)
        ).all()
        detail = layout.table(
            ["Field", "Value"],
            [
                ["Verdict", _verdict(chosen.verdict)],
                ["Reason", layout.text(chosen.reason)],
                ["Violations", layout.text(", ".join(row.reason for row in violations) or None)],
                ["Requested", layout.tao(chosen.requested_rao)],
                ["Permitted", layout.tao(chosen.permitted_rao)],
                ["Cash snapshot", layout.tao(chosen.cash_rao)],
                ["Block", layout.number(chosen.block_number)],
                ["execution_enabled", layout.text(False)],
            ],
        )
        parts.append(layout.section("Decision", detail))
    if verdict is not None and not rows:
        parts.append('<p class="muted">No decision matches this verdict.</p>')
    return 200, layout.page("Risk", "".join(parts), active="/btrs")


def _filters(verdict: str | None) -> str:
    links = ['<a href="/btrs">All</a>']
    for name in ("APPROVE", "REDUCE", "REJECT"):
        current = ' class="active"' if name == verdict else ""
        links.append(f'<a{current} href="/btrs?verdict={name}">{name}</a>')
    return f'<p class="chips">{"".join(links)}</p>'


def _table(rows: list[RiskDecision]) -> str:
    body = []
    for row in rows:
        body.append(
            [
                f'<a href="/btrs?decision={row.decision_id}">{row.decision_id[:12]}</a>',
                layout.text(row.signal_id),
                layout.number(row.block_number),
                layout.text(row.action),
                _verdict(row.verdict),
                layout.text(row.reason),
                layout.tao(row.permitted_rao),
            ]
        )
    return layout.table(
        ["Decision", "Signal", "Block", "Action", "Verdict", "Reason", "Permitted"],
        body,
        numeric={2, 6},
    )


def _verdict(verdict: str) -> str:
    tone = {"APPROVE": "ok", "REDUCE": "warn", "REJECT": "bad"}.get(verdict, "")
    return layout.badge(verdict, tone)
