"""Shared pipeline status. Figures come from one database session. Live execution stays off."""

from __future__ import annotations

import html

from sqlalchemy.orm import Session

from app.api import layout
from app.setup.flow import pipeline


def render_environment(session: Session, *, environment: str, research_name: str, paper_name: str) -> str:
    stages = pipeline(session)
    split = research_name and paper_name and research_name != paper_name
    note = (
        f"Environment {environment or 'unset'}. Research database {research_name or 'unset'}. "
        f"Paper database {paper_name or 'unset'}."
    )
    if split:
        note += " These names differ, so a row written on one database is not visible to a worker on the other."
    else:
        note += " Collector, analytics, strategies, quotes, paper, and dry-run read this same database when their URLs match."
    items = []
    for index, stage in enumerate(stages, start=1):
        items.append(
            "<li>"
            f'<span class="n {"done" if stage.status == "ok" else "next"}">{index}</span>'
            f"<div><strong>{html.escape(stage.title)}</strong> "
            f'<span class="badge{" ok" if stage.status == "ok" else ""}">{html.escape(stage.status)}</span>'
            f"<p>Last write {html.escape(stage.last_write)}. Lag {html.escape(stage.lag)}. {html.escape(stage.detail)}</p></div></li>"
        )
    body = (
        f'<p class="note">{html.escape(note)}</p>'
        '<ol class="steps">' + "".join(items) + "</ol>"
        '<p class="field-help">Live execution stays off. A waiting stage is not an error by itself. '
        "Open Setup to create a paper account on the paper database.</p>"
    )
    return layout.page("Environment", layout.section("Pipeline", body), active="/environment")
