"""Read-only dry-run page. Figures come from stored rows. The page does not submit a transaction."""

from __future__ import annotations

import html

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import layout
from app.api.btss_read import checkpoint as strategy_checkpoint
from app.database.models import CollectionCheckpoint
from app.database.models.btps import PaperOrder, PaperWorker
from app.database.models.btes import ExecutionAlert, ExecutionCall, ExecutionCheckpoint, ExecutionEvent, ExecutionOrder
from app.database.models.btrs import RiskDecision
from app.execution.policy import SPECS

_NOTE = "Dry-run record. Not a blockchain transaction. execution_enabled stays false."
_PENDING = frozenset({"CREATED", "VALIDATING", "VALIDATED"})


def render_btes(session: Session, *, order_key: str | None) -> tuple[int, str]:
    orders = session.scalars(select(ExecutionOrder).order_by(ExecutionOrder.order_key).limit(50)).all()
    parts = [layout.section("Dry run", _status(session), _NOTE), _readiness(session), _orders(orders)]
    if order_key is None and not orders:
        parts.insert(0, layout.state_block(200, "no_orders", "No dry-run order."))
        parts.append('<p class="muted">No dry-run order.</p>')
        return 200, layout.page("Dry run", "".join(parts), active="/btes")
    if order_key is None:
        parts.append(_groups(orders))
        parts.append(layout.section("Audit", _events(session, None) or '<p class="muted">No stored event.</p>'))
        return 200, layout.page("Dry run", "".join(parts), active="/btes")
    order = session.get(ExecutionOrder, order_key)
    if order is None:
        parts.insert(0, layout.state_block(404, "not_found", "Dry-run order was not found."))
        return 404, layout.page("Dry run", "".join(parts), active="/btes")
    parts.append(_detail(session, order))
    return 200, layout.page("Dry run", "".join(parts), active="/btes")


def _status(session: Session) -> str:
    row = session.get(ExecutionCheckpoint, 1)
    if row is None:
        body = [["Checkpoint", layout.text(None)], ["execution_enabled", layout.text(False)]]
    else:
        body = [
            ["Halted", layout.text(row.halted)],
            ["Last sequence", layout.text(row.last_sequence)],
            ["Updated", layout.when(row.updated_at)],
            ["execution_enabled", layout.text(row.execution_enabled)],
        ]
    return layout.table(["Field", "Value"], body)


def _readiness(session: Session) -> str:
    live = session.get(CollectionCheckpoint, "live_blocks")
    liquidity = session.get(CollectionCheckpoint, "analytics_liquidity")
    strategy = strategy_checkpoint(session)
    rows = [
        ["Chain head", layout.text(None if live is None else live.last_block)],
        ["Chain spec", _spec(None if live is None else live.spec_version)],
        ["Strategy watermark", layout.text(None if strategy is None else strategy.watermark_block)],
        ["Liquidity watermark", layout.text(None if liquidity is None else liquidity.last_block)],
        ["Paper workers running", layout.text(_paper_running(session))],
        ["Latest paper order", layout.text(_latest_paper_order(session))],
    ]
    return layout.section(
        "Upstream",
        layout.table(["Field", "Value"], rows),
        "Stored checkpoints. Paper results are a readiness input. A missing value stays withheld. Live execution stays off.",
    )


def _paper_running(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(PaperWorker).where(PaperWorker.status == "running")) or 0)


def _latest_paper_order(session: Session) -> str | None:
    row = session.scalars(select(PaperOrder).order_by(PaperOrder.id.desc()).limit(1)).first()
    if row is None:
        return None
    return f"{row.id} {row.status}"


def _spec(spec_version: int | None) -> str:
    if spec_version is None:
        return layout.text(None)
    label = str(spec_version) if spec_version in SPECS else f"{spec_version} unsupported"
    return layout.text(label)


def _orders(rows: list[ExecutionOrder]) -> str:
    body = []
    for row in rows:
        href = html.escape(row.order_key, quote=True)
        body.append(
            [
                f'<a href="/btes?order={href}">{layout.text(row.order_key)}</a>',
                layout.text(row.state),
                layout.text(row.reason),
                _spec(row.spec_version),
                layout.tao(row.permitted_rao),
                layout.text(row.execution_enabled),
            ]
        )
    table = layout.table(["Order", "State", "Reason", "Spec", "Permitted TAO", "execution_enabled"], body, numeric={4})
    return layout.section("Orders", table or '<p class="muted">No dry-run order.</p>')


def _groups(rows: list[ExecutionOrder]) -> str:
    pending = [row.order_key for row in rows if row.state in _PENDING]
    expired = [row.order_key for row in rows if row.state == "EXPIRED"]
    rejected = [row.order_key for row in rows if row.state == "REJECTED"]
    lines = [
        ["Pending", layout.text(", ".join(pending) if pending else None)],
        ["Expired", layout.text(", ".join(expired) if expired else None)],
        ["Rejected", layout.text(", ".join(rejected) if rejected else None)],
    ]
    note = "No pending dry-run." if not pending else "Pending orders are created, validating, or validated."
    return layout.section("Queue", layout.table(["Group", "Orders"], lines), note)


def _detail(session: Session, order: ExecutionOrder) -> str:
    call = session.get(ExecutionCall, order.intent_id) if order.intent_id else None
    decision = None
    if order.decision_id:
        decision = session.scalar(select(RiskDecision).where(RiskDecision.decision_id == order.decision_id))
    alerts = session.scalars(
        select(ExecutionAlert).where(ExecutionAlert.order_key == order.order_key).order_by(ExecutionAlert.id.desc()).limit(20)
    ).all()
    warnings = [row for row in alerts if row.code in {"stale", "missing_expiry"}]
    validation = [
        ["Decision", layout.text(order.decision_id)],
        ["Risk verdict", layout.text(None if decision is None else decision.verdict)],
        ["Call", layout.text(None if call is None else call.call_name)],
        ["Call hash", layout.text(None if call is None else call.call_hash)],
        ["Direction", layout.text(None if call is None else call.direction)],
        ["Output", layout.tao(None if call is None else call.output_rao)],
        ["Fee", layout.tao(None if call is None else call.fee_rao)],
        ["Inclusion fee", layout.tao(None if call is None else call.inclusion_fee_rao)],
        ["Slippage", layout.tao(None if call is None else call.slippage_rao)],
        ["Call complete", layout.text(None if call is None else call.complete)],
        ["SCALE bytes", layout.text(None)],
        ["execution_enabled", layout.text(order.execution_enabled)],
    ]
    warning = layout.table(["When", "Code"], [[layout.when(row.created_at), layout.text(row.code)] for row in warnings])
    history = _events(session, order.order_key)
    return "".join(
        [
            layout.section("Validation", layout.table(["Field", "Value"], validation), "No stored decision." if decision is None else "Verdict from the stored risk decision."),
            layout.section("Expiration", warning or '<p class="muted">No expiration warning.</p>'),
            layout.section("Audit", history or '<p class="muted">No stored event.</p>'),
        ]
    )


def _events(session: Session, order_key: str | None) -> str:
    query = select(ExecutionEvent)
    if order_key is not None:
        query = query.where(ExecutionEvent.order_key == order_key)
    rows = session.scalars(query.order_by(ExecutionEvent.sequence.desc()).limit(50)).all()
    body = [
        [layout.text(row.sequence), layout.text(row.state), layout.text(row.reason), layout.when(row.at)]
        for row in rows
    ]
    return layout.table(["Sequence", "State", "Reason", "At"], body, numeric={0})
