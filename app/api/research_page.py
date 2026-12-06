"""Read-only research screen. The API key is never rendered."""

from __future__ import annotations

import html

from app.api.layout import page
from app.application.research_agent import recommendation_mark
from app.application.research_review import accept_late, screen_recommendation


def render_research(
    *,
    ranking_decision: str | None,
    ranking_source: str | None,
    model: str,
    config_version: str,
    key_present: bool,
    provider: str,
    api_style: str,
    preregistration_sha256: str | None = None,
    chain_settings_version: str | None = None,
    score_revision: str | None = None,
    evaluation_stale: bool = True,
    can_edit: bool = False,
    viewer_reason: str = "Sign in as an admin to change the model.",
    shortlist: tuple[dict, ...] = (),
    evidence: dict | None = None,
    replay_reason: str = "No completed replay is stored for this pin.",
    refusal_reasons: tuple[str, ...] = (),
    selected_snapshot: str = "",
    result_snapshot: str = "",
    historical: bool = True,
    fixture: bool = False,
    base_url: str = "https://api.x.ai/v1",
    source_note: str = "",
) -> str:
    mark = recommendation_mark(ranking_decision if ranking_source == "warehouse" else None)
    show_result = accept_late(selected_snapshot or "current", result_snapshot or selected_snapshot or "current")
    heading = html.escape(selected_snapshot or "unrecorded")
    decision = html.escape(ranking_decision or "unrecorded")
    source = html.escape(ranking_source or "none")
    checksum = html.escape(preregistration_sha256 or "unrecorded")
    rows = ""
    if show_result and shortlist:
        items = "".join(
            f"<li>rank {html.escape(str(row.get('shortlist_rank')))} "
            f"lifecycle {html.escape(str(row.get('lifecycle_id')))} "
            f"score {html.escape(str(row.get('score')))}</li>"
            for row in shortlist
        )
        rows = f"<ul>{items}</ul>"
    elif show_result and ranking_decision == "INSUFFICIENT":
        rows = "<p>No qualifying sample.</p>"
    evidence_html = "<p>Evidence is incomplete.</p>"
    if evidence:
        evidence_html = (
            f"<p id='evidence' tabindex='0'>Lifecycle {html.escape(str(evidence.get('lifecycle_id')))}. "
            f"{html.escape(str(evidence.get('summary') or 'missing'))}.</p>"
        )
    form = (
        "<form method='post' action='/research/settings'>"
        f"<label>Model <input name='model' value='{html.escape(model)}'></label>"
        f"<label>Provider <input name='provider' value='{html.escape(provider)}'></label>"
        f"<label>Base URL <input name='base_url' value='{html.escape(base_url)}'></label>"
        f"<label>API style <input name='api_style' value='{html.escape(api_style)}'></label>"
        "<label>Temperature <input name='temperature' value='0'></label>"
        "<button type='submit' accesskey='s'>Save model settings</button>"
        "</form>"
        if can_edit
        else f"<p>Settings are disabled. {html.escape(viewer_reason)}</p>"
    )
    label = "Fixture." if fixture else "Historical." if historical else ""
    reasons = ", ".join(html.escape(item) for item in refusal_reasons) or "none"
    body = f"""
{source_note}
<p class="note">Paper research. Not a trading instruction. execution_enabled stays false. {label}</p>
<section id="ranking">
<h2>Ranking edge</h2>
<p>Snapshot {heading}.</p>
<p>Warehouse decision: {decision} ({source}).</p>
<p>Recommendation: <strong>{mark}</strong>.</p>
<p>Pre-registration {checksum}. Chain settings {html.escape(chain_settings_version or 'unrecorded')}. Score revision {html.escape(score_revision or 'unrecorded')}.</p>
<p>Prompt 3 refusals: {reasons}.</p>
<p>A fixture PASS does not validate the shortlist.</p>
{rows}
</section>
<section>
<h2>Evidence</h2>
<a href="#evidence" accesskey="e">Evidence</a>
{evidence_html}
</section>
<section>
<h2>Paper replay</h2>
<p>{html.escape(replay_reason)}</p>
</section>
<section>
<h2>Model</h2>
<p>Provider {html.escape(provider)}. Style {html.escape(api_style)}. Model {html.escape(model)}. Config {html.escape(config_version)}.</p>
<p>API key present: {"yes" if key_present else "no"}.</p>
<p>Evaluation stale: {"yes" if evaluation_stale else "no"}.</p>
{form}
</section>
"""
    return page("Research", body, active="/research")


def screen_from_row(row: dict | None, **kwargs) -> dict:
    """Arguments for the page from the latest stored warehouse row."""
    mark_source = row.get("source") if row else None
    return {
        "chain_settings_version": None if row is None else row.get("chain_settings_version"),
        "preregistration_sha256": None if row is None else row.get("preregistration_sha256"),
        "ranking_decision": None if row is None else row.get("decision"),
        "ranking_source": mark_source,
        "recommendation": screen_recommendation(row),
        "score_revision": None if row is None else row.get("score_revision"),
        **kwargs,
    }
