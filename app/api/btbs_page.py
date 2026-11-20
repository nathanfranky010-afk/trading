"""Read-only BTBS page. The stored rows are simulations."""

from __future__ import annotations

import html
from decimal import Decimal

from sqlalchemy.orm import Session

from app.api.btbs_read import equity, folds, list_runs, metrics, trades, trials, warnings
from app.api.btss_read import dump_row, utc_text


def render_btbs(session: Session) -> str:
    runs, _nxt = list_runs(session, limit=20, cursor_id=None, started_from=None, started_to=None)
    parts = [
        "<p>Stored simulations. Not trading instructions. execution_enabled stays false.</p>",
    ]
    if not runs:
        parts.append("<p>No stored runs.</p>")
    for run in runs:
        row = dump_row(run)
        parts.append(f"<h2>Run {html.escape(str(row['id']))}</h2>")
        parts.append(f"<p>{html.escape(str(row['fidelity_label']))}. {html.escape(str(row['statement']))}</p>")
        parts.append("<h3>Equity</h3><ul>")
        points = equity(session, run.id)
        for point in points:
            tao = "empty" if point.tao_equity_rao is None else str(point.tao_equity_rao)
            usd = "empty" if point.usd_equity is None else str(point.usd_equity)
            parts.append(f"<li>{html.escape(utc_text(point.as_of))}: tao {html.escape(tao)}, usd {html.escape(usd)}</li>")
        parts.append("</ul>")
        drop = _drawdown(points)
        parts.append(f"<p>Drawdown rao {html.escape(drop)}.</p>")
        parts.append("<h3>Warnings</h3><ul>")
        for warning in warnings(session, run.id):
            parts.append(f"<li>{html.escape(warning.code)}: {html.escape(warning.detail)}</li>")
        parts.append("</ul><h3>Trades</h3><ul>")
        for trade in trades(session, run.id):
            parts.append(
                f"<li>{html.escape(str(trade['action']))} {html.escape(str(trade['status']))} {html.escape(str(trade['rejection_reason']))}</li>"
            )
        parts.append("</ul><h3>Metrics</h3><ul>")
        for metric in metrics(session, run.id):
            shown = "empty" if metric.value is None or not metric.applicable else str(metric.value)
            parts.append(f"<li>{html.escape(metric.name)} {html.escape(shown)}</li>")
        parts.append("</ul><h3>Folds</h3><ul>")
        for fold in folds(session, run.id):
            parts.append(f"<li>fold {fold.fold_index} test {fold.test_start_block}</li>")
        parts.append("</ul><h3>Trials</h3><ul>")
        for trial in trials(session, run.id):
            parts.append(f"<li>trial {trial.trial_index} failed {html.escape(str(trial.failed).lower())}</li>")
        parts.append("</ul>")
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"color-scheme\" content=\"light\"><title>BTBS</title>"
        "<style>body{background:#fff;color:#111;font-family:sans-serif;margin:1.5rem}</style></head>"
        "<body><h1>BTBS simulations</h1>" + "".join(parts) + "</body></html>"
    )


def _drawdown(points: list[object]) -> str:
    equities: list[int] = []
    for point in points:
        value = getattr(point, "tao_equity_rao")
        if value is None:
            return "empty"
        equities.append(int(value if not isinstance(value, Decimal) else value))
    if not equities:
        return "empty"
    peak = equities[0]
    worst = 0
    for value in equities:
        if value > peak:
            peak = value
        worst = max(worst, peak - value)
    return str(worst)
