"""Read-only research screen. The API key is never rendered."""

from __future__ import annotations

from app.api.layout import page
from app.application.research_agent import recommendation_mark


def render_research(
    *,
    ranking_decision: str | None,
    ranking_source: str | None,
    model: str,
    config_version: str,
    key_present: bool,
    provider: str,
    api_style: str,
) -> str:
    mark = recommendation_mark(ranking_decision if ranking_source == "warehouse" else None)
    body = f"""
<p class="note">Paper research. Not a trading instruction. execution_enabled stays false.</p>
<section>
<h2>Ranking edge</h2>
<p>Warehouse decision: {ranking_decision or "unrecorded"} ({ranking_source or "none"}).</p>
<p>Recommendation: <strong>{mark}</strong>.</p>
<p>A fixture PASS does not validate the shortlist.</p>
</section>
<section>
<h2>Model</h2>
<p>Provider {provider}. Style {api_style}. Model {model}. Config {config_version}.</p>
<p>API key present: {"yes" if key_present else "no"}.</p>
</section>
"""
    return page("Research", body, active="/research")
