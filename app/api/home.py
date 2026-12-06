"""Landing page: one card per research page with its current watermark."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.pipeline import INGESTION
from app.api.btbs_read import list_runs
from app.api.readiness import evaluate
from app.database.models.btrs import RiskDecision
from app.database.models.btes import ExecutionOrder
from app.database.models.btps import PaperAccount
from app.api.btss_read import checkpoint as strategy_checkpoint
from app.api.data_source import source_line
from app.api.layout import number, page, section, when
from app.api.live_view import REFRESH_SECONDS, live_section
from app.database.models import CollectionCheckpoint


def next_step(*, has_account: bool, approved: bool, running: bool, account_id: int | None) -> tuple[str, str]:
    """The one action a beginner should take. Later steps stay links, not automatic actions."""
    if not has_account or account_id is None:
        return "Create your paper account", "/setup?step=account"
    if not approved:
        return "Approve a strategy", f"/setup?step=strategy&account={account_id}"
    if not running:
        return "Arm paper trading", f"/setup?step=arm&account={account_id}"
    return "Paper trading is armed. Open it to see the balance.", f"/btps?account={account_id}&store=paper"


def render_home(session: Session) -> str:
    ingestion = session.get(CollectionCheckpoint, INGESTION)
    analytics = session.scalars(
        select(CollectionCheckpoint).where(CollectionCheckpoint.stream.like("analytics_%"))
    ).all()
    strategy = strategy_checkpoint(session)
    runs, _cursor = list_runs(session, limit=1, cursor_id=None, started_from=None, started_to=None)
    if ingestion is None or ingestion.last_block is None:
        collected = "Data not yet collected."
    else:
        collected = f"Collected through block {number(ingestion.last_block)}, {when(ingestion.updated_at)}."
    groups = (
        (
            "Markets",
            (
                ("/dashboard", "Analytics", f"{collected} {len(analytics)} analytics datasets have a checkpoint."),
                (
                    "/btss",
                    "Signals",
                    "No strategy checkpoint yet."
                    if strategy is None
                    else f"Strategy watermark block {number(strategy.watermark_block)}.",
                ),
            ),
        ),
        (
            "Research",
            (
                ("/btbs", "Simulations", "Stored backtest runs are available." if runs else "No stored runs."),
                (
                    "/btrs",
                    "Risk",
                    "Stored risk decisions are available."
                    if session.scalars(select(RiskDecision.id).limit(1)).first() is not None
                    else "No stored decisions.",
                ),
                (
                    "/btps",
                    "Paper",
                    "A simulated paper account is stored."
                    if session.scalars(select(PaperAccount.id).limit(1)).first() is not None
                    else "No paper account.",
                ),
                (
                    "/btes",
                    "Dry run",
                    "A dry-run order is stored."
                    if session.scalars(select(ExecutionOrder.order_key).limit(1)).first() is not None
                    else "No dry-run order.",
                ),
            ),
        ),
        ("Operations", (("/readiness", "Readiness", _readiness(session)),)),
    )
    guide = _guide(session)
    body = "".join(
        section(label, '<div class="cards">' + "".join(
            f'<a href="{href}"><b>{title}</b><p>{detail}</p></a>' for href, title, detail in cards
        ) + "</div>")
        for label, cards in groups
    )
    refresh = None if ingestion is None or ingestion.last_block is None else REFRESH_SECONDS
    return page("Home", source_line(session, kind="live") + live_section(session) + guide + body, active="/", refresh=refresh)


def _guide(session: Session) -> str:
    from app.database.models.btps import PaperWorker
    from app.database.models.btss import StrategyReview
    from app.paper.account import snapshot

    account = session.scalars(select(PaperAccount).where(PaperAccount.mode == "REALTIME_PAPER").order_by(PaperAccount.id.desc())).first()
    if account is None:
        account = session.scalars(select(PaperAccount).order_by(PaperAccount.id.desc())).first()
    approved = session.scalar(select(StrategyReview.id).where(StrategyReview.status == "APPROVED").limit(1)) is not None
    worker = None if account is None else session.get(PaperWorker, account.id)
    running = worker is not None and worker.status == "running"
    title, href = next_step(
        has_account=account is not None,
        approved=approved,
        running=running,
        account_id=None if account is None else account.id,
    )
    checks = (
        (account is not None, "Paper account"),
        (approved, "Strategy approved"),
        (running, "Paper trading armed"),
    )
    items = "".join(
        f'<li><span class="n {"done" if done else "next"}">{index}</span><div><strong>{label}</strong></div></li>'
        for index, (done, label) in enumerate(checks, start=1)
    )
    if account is None:
        money = "<p>No paper account. The opening amount in Setup is 100 TAO, so a 1 TAO order can fit.</p>"
    else:
        try:
            view = snapshot(session, account.id)
            money = f"<p>{account.name}: cash {number(view.tao_rao)} rao, realized {number(view.realized_tao_rao)} rao.</p>"
        except Exception:
            money = f"<p>{account.name} is stored. The balance is not readable yet.</p>"
    return section(
        "Start here",
        f'<p><a href="{href}">{title}</a></p><ol class="steps">{items}</ol>{money}',
        "Setup, approval, and arming stay on their own confirm buttons. Live execution stays off.",
    )


def _readiness(session: Session) -> str:
    checks = evaluate(session)
    systems = ("BTIS", "BTAS", "BTSS", "BTBS", "BTRS", "BTPS", "BTES")
    ready = [name for name in systems if any(check.system == name for check in checks) and all(check.ready for check in checks if check.system == name)]
    if not ready:
        return "No system is READY."
    return "READY: " + ", ".join(ready) + "."
