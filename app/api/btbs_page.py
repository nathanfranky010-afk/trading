"""Read-only BTBS page. The stored rows are simulations."""

from __future__ import annotations

import html
from decimal import Decimal

from sqlalchemy.orm import Session

from app.api.btbs_read import equity, folds, list_runs, metrics, trades, trials, warnings
from app.api.btss_read import dump_row
from app.api.layout import badge, page, table, tao, text, when


def render_btbs(session: Session) -> str:
    runs, _nxt = list_runs(session, limit=20, cursor_id=None, started_from=None, started_to=None)
    parts = ['<p class="note">Stored simulations. Not trading instructions. execution_enabled stays false.</p>']
    if not runs:
        parts.append('<section><p class="muted">No stored runs.</p></section>')
    for run in runs:
        row = dump_row(run)
        points = equity(session, run.id)
        run_warnings = warnings(session, run.id)
        run_trades = trades(session, run.id)
        run_metrics = metrics(session, run.id)
        run_folds = folds(session, run.id)
        run_trials = trials(session, run.id)
        stats = [
            (tao(_drawdown(points)), "Max drawdown (TAO)"),
            (str(len(run_trades)), "Orders"),
            (str(len(run_warnings)), "Warnings"),
            (str(len(run_folds)), "Folds"),
            (str(len(run_trials)), "Trials"),
        ]
        cells = "".join(f'<div class="stat"><b>{value}</b><span>{label}</span></div>' for value, label in stats)
        details = [
            _block(
                "Metrics",
                table(
                    ["Metric", "Value"],
                    [[html.escape(m.name), text(None if m.value is None or not m.applicable else m.value)] for m in run_metrics],
                    numeric={1},
                ),
            ),
            _block(
                "Equity",
                table(
                    ["As of", "TAO", "USD"],
                    [[when(p.as_of), tao(p.tao_equity_rao), text(p.usd_equity)] for p in points],
                    numeric={1, 2},
                    scroll=True,
                ),
            ),
            _block(
                "Orders",
                table(
                    ["Action", "Status", "Rejection"],
                    [[text(t["action"]), text(t["status"]), text(t["rejection_reason"])] for t in run_trades],
                    scroll=True,
                ),
            ),
            _block(
                "Warnings",
                table(["Code", "Detail"], [[badge(w.code, "warn"), html.escape(w.detail)] for w in run_warnings]),
            ),
            _block(
                "Folds and trials",
                table(["Fold", "Test start block"], [[str(f.fold_index), text(f.test_start_block)] for f in run_folds])
                + table(["Trial", "Failed"], [[str(t.trial_index), str(t.failed).lower()] for t in run_trials]),
            ),
        ]
        parts.append(
            f"<section><h2>Run {html.escape(str(row['id']))}</h2>"
            f'<p class="note">{html.escape(str(row["fidelity_label"]))}. {html.escape(str(row["statement"]))}</p>'
            f'<div class="summary">{cells}</div>{"".join(details)}</section>'
        )
    return page("Simulations", "".join(parts), active="/btbs")


def _block(title: str, body: str) -> str:
    empty = '<p class="muted">None.</p>'
    return f"<details><summary>{html.escape(title)}</summary>{body or empty}</details>"


def _drawdown(points: list[object]) -> int | None:
    equities: list[int] = []
    for point in points:
        value = getattr(point, "tao_equity_rao")
        if value is None:
            return None
        equities.append(int(value if not isinstance(value, Decimal) else value))
    if not equities:
        return None
    peak = equities[0]
    worst = 0
    for value in equities:
        if value > peak:
            peak = value
        worst = max(worst, peak - value)
    return worst
