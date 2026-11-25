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
from app.api.layout import number, page, section, when
from app.api.live_view import REFRESH_SECONDS, live_section
from app.database.models import CollectionCheckpoint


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
    body = "".join(
        section(label, '<div class="cards">' + "".join(
            f'<a href="{href}"><b>{title}</b><p>{detail}</p></a>' for href, title, detail in cards
        ) + "</div>")
        for label, cards in groups
    )
    refresh = None if ingestion is None or ingestion.last_block is None else REFRESH_SECONDS
    return page("Research", live_section(session) + body, active="/", refresh=refresh)


def _readiness(session: Session) -> str:
    checks = evaluate(session)
    systems = ("BTIS", "BTAS", "BTSS", "BTBS", "BTRS", "BTPS", "BTES")
    ready = [name for name in systems if any(check.system == name for check in checks) and all(check.ready for check in checks if check.system == name)]
    if not ready:
        return "No system is READY."
    return "READY: " + ", ".join(ready) + "."
