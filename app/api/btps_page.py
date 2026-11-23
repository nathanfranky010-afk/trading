"""Read-only paper accounts. Figures come from stored rows. The page does not submit a transaction."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import layout
from app.database.models.btps import (
    PaperAccount,
    PaperAlert,
    PaperFill,
    PaperOrder,
    PaperSnapshot,
    PaperWorker,
)
from app.paper.account import snapshot


def render_btps(session: Session, *, account_id: int | None) -> tuple[int, str]:
    accounts = session.scalars(select(PaperAccount).order_by(PaperAccount.id).limit(50)).all()
    parts = [
        layout.section(
            "Accounts",
            _accounts(accounts),
            "Simulated paper account. Not a blockchain transaction. execution_enabled stays false.",
        )
    ]
    if account_id is None and not accounts:
        parts.insert(0, layout.state_block(200, "no_accounts", "No paper account."))
        parts.append('<p class="muted">No paper account.</p>')
        return 200, layout.page("Paper", "".join(parts), active="/btps")
    if account_id is None:
        return 200, layout.page("Paper", "".join(parts), active="/btps")
    account = session.get(PaperAccount, account_id)
    if account is None:
        parts.insert(0, layout.state_block(404, "not_found", "Paper account was not found."))
        return 404, layout.page("Paper", "".join(parts), active="/btps")
    parts.append(_detail(session, account))
    return 200, layout.page("Paper", "".join(parts), active="/btps")


def _accounts(rows: list[PaperAccount]) -> str:
    body = [
        [f'<a href="/btps?account={row.id}">{layout.text(row.name)}</a>', layout.tao(row.initial_tao_rao), layout.text(False)]
        for row in rows
    ]
    return layout.table(["Account", "Opening TAO", "execution_enabled"], body, numeric={1})


def _detail(session: Session, account: PaperAccount) -> str:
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
            ["Realized", layout.tao(view.realized_tao_rao)],
            ["Unrealized", layout.tao(None)],
            ["Checkpoint", layout.text(None if worker is None else worker.last_signal_id)],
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
                layout.tao(None if fill is None else fill.output_rao),
                layout.tao(None if fill is None else fill.fee_rao),
            ]
        )
    curve = _curve(points)
    body = "".join(
        [
            layout.section("Portfolio", balance + positions),
            layout.section("Equity", curve, "Stored snapshot equity. A missing equity point is not drawn as zero."),
            layout.section("Orders", layout.table(["Status", "Action", "Reason", "Requested", "Output", "Fee"], order_rows, numeric={3, 4, 5})),
            layout.section("Alerts", layout.table(["Code", "Message"], [[layout.text(row.code), layout.text(row.message)] for row in alerts])),
        ]
    )
    return body


def _curve(points: list[PaperSnapshot]) -> str:
    observed = [point.equity_tao_rao for point in points]
    if sum(point is not None for point in observed) < 2:
        return '<p class="muted">No stored equity curve.</p>'
    return layout.series_svg(observed)
