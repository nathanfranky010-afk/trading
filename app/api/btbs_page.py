"""Read-only BTBS page. The stored rows are simulations; runs start from the btis-backtest command."""

from __future__ import annotations

import html
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.api.btbs_read import block_times, equity, list_runs, manifests, metric_values, run_row, strategies, trades, warnings
from app.api.layout import badge, decimal, page, section, state_block, table, tao, text, when

STATUSES = ("completed", "failed", "running", "planned", "cancelled")
STATUS_TONES = {"completed": "ok", "failed": "bad", "running": "warn"}
START_COMMAND = (
    "python -m app.workers.backtest run --strategy buy_and_hold --netuids 1 "
    "--from-block FROM --to-block TO --capital-tao 100 --order-size-tao 10"
)
METRIC_LABELS = (
    ("net_pnl_tao_rao", "Net P&L (TAO)", "tao"),
    ("gross_pnl_tao_rao", "Gross P&L before fees (TAO)", "tao"),
    ("total_return", "Total return", "pct"),
    ("max_drawdown_tao_rao", "Max drawdown (TAO)", "tao"),
    ("drawdown_blocks", "Drawdown length (blocks)", "int"),
    ("volatility", "Return volatility per point", "pct"),
    ("sharpe", "Sharpe", "ratio"),
    ("sortino", "Sortino", "ratio"),
    ("win_rate", "Win rate", "pct"),
    ("profit_factor", "Profit factor", "ratio"),
    ("expectancy_tao_rao", "Expectancy per trade (TAO)", "tao"),
    ("fees_tao_rao", "Fees (TAO)", "tao"),
    ("turnover", "Turnover", "ratio"),
    ("holding_blocks", "Mean holding (blocks)", "int"),
    ("rejected_orders", "Rejected orders", "int"),
)


def render_btbs(
    session: Session,
    *,
    run_id: int | None = None,
    strategy: str | None = None,
    status: str | None = None,
    netuid: int | None = None,
    compare: list[int] | None = None,
) -> tuple[int, str]:
    parts = ['<p class="note">Stored simulations. Not trading instructions. execution_enabled stays false.</p>']
    runs, _nxt = list_runs(
        session, limit=50, cursor_id=None, started_from=None, started_to=None, strategy=strategy, status=status, netuid=netuid
    )
    filtered = bool(strategy or status or netuid is not None)
    parts.append(_filters(session, strategy, status, netuid))
    if not runs and not filtered:
        parts.append(
            section(
                "Run history",
                '<p class="muted">No stored runs.</p>'
                "<p>Runs are started from the command line and stored in the research database. "
                "This page does not start or change runs.</p>"
                f"<pre>{html.escape(START_COMMAND)}</pre>",
            )
        )
    elif not runs:
        parts.append(section("Run history", '<p class="muted">No run matches these filters.</p>'))
    else:
        parts.append(_history(session, runs))
    code = 200
    if compare:
        parts.append(_comparison(session, compare))
    if run_id is not None:
        run = run_row(session, run_id)
        if run is None:
            code = 404
            parts.append(section("Run", state_block(404, "not_found", f"Run {run_id} is not stored.")))
        else:
            parts.append(_detail(session, run))
    return code, page("Simulations", "".join(parts), active="/btbs")


def _filters(session: Session, strategy: str | None, status: str | None, netuid: int | None) -> str:
    names = strategies(session)
    options = '<option value="">All</option>' + "".join(
        f'<option value="{html.escape(name)}"{" selected" if name == strategy else ""}>{html.escape(name)}</option>' for name in names
    )
    statuses = '<option value="">All</option>' + "".join(
        f'<option value="{name}"{" selected" if name == status else ""}>{name}</option>' for name in STATUSES
    )
    value = "" if netuid is None else str(netuid)
    return (
        '<form class="filters" method="get" action="/btbs">'
        f'<label>Strategy<select name="strategy">{options}</select></label>'
        f'<label>Subnet (netuid)<input name="netuid" inputmode="numeric" size="6" value="{value}"></label>'
        f'<label>Status<select name="status">{statuses}</select></label>'
        "<button>Filter</button></form>"
    )


def _history(session: Session, runs: list) -> str:
    values = metric_values(session, [run.id for run in runs])
    times = block_times(session, {block for run in runs for block in (run.from_block, run.to_block) if block is not None})
    rows = []
    for run in runs:
        metric = values.get(run.id, {})
        rows.append(
            [
                f'<input type="checkbox" name="compare" value="{run.id}" aria-label="Compare run {run.id}">',
                f'<a href="/btbs?run={run.id}">{run.id}</a>',
                badge(run.status, STATUS_TONES.get(run.status, "")),
                text(run.strategy),
                text(_netuids(run.netuids)),
                _range(run, times),
                tao(run.initial_capital_rao),
                tao(run.final_value_rao),
                _signed_tao(run.net_pnl_rao),
                _pct(run.total_return),
                tao(_int(metric.get("max_drawdown_tao_rao"))),
                html.escape(run.error or ""),
            ]
        )
    body = table(
        ["", "Run", "Status", "Strategy", "Subnets", "Range", "Initial capital", "Final value", "Net P&L", "Return", "Max drawdown", "Error"],
        rows,
        numeric={6, 7, 8, 9, 10},
        scroll=True,
    )
    return section(
        "Run history",
        f'<form method="get" action="/btbs">{body}<p><button>Compare selected</button></p></form>',
        "Values in TAO. Final value is cash after the end-of-run close at the stored runtime quote.",
    )


def _detail(session: Session, run) -> str:
    values = metric_values(session, [run.id]).get(run.id, {})
    points = equity(session, run.id)
    orders = trades(session, run.id)
    notes = warnings(session, run.id)
    stored = manifests(session, run.id)
    times = block_times(session, {block for block in (run.from_block, run.to_block) if block is not None})
    parts: list[str] = []
    if run.status == "failed":
        parts.append(state_block(422, "simulation_failed", run.error or "The run failed without a recorded reason."))
    elif run.status == "running":
        parts.append(state_block(202, "running", "The run has not finished. Refresh to see its result."))
    drawdown = _int(values.get("max_drawdown_tao_rao"))
    if drawdown is None and run.status != "failed":
        drawdown = _drawdown(points)
    sharpe = values.get("sharpe")
    stats = [
        (badge(run.status, STATUS_TONES.get(run.status, "")), "Status"),
        (tao(run.initial_capital_rao), "Initial capital (TAO)"),
        (tao(run.final_value_rao), "Final portfolio value (TAO)"),
        (_signed_tao(run.net_pnl_rao), "Net P&L (TAO)"),
        (_pct(run.total_return), "Total return"),
        (tao(drawdown), "Max drawdown (TAO)"),
        (_ratio(sharpe) if sharpe is not None else '<span class="muted">not computed</span>', "Sharpe"),
        (_pct(values.get("win_rate")), "Win rate"),
        (_ratio(values.get("profit_factor")), "Profit factor"),
        (str(sum(1 for order in orders if order["status"] == "filled")), "Filled orders"),
    ]
    cells = "".join(f'<div class="stat"><b>{value}</b><span>{label}</span></div>' for value, label in stats)
    parts.append(f'<div class="summary">{cells}</div>')
    config = run.strategy_config if run.strategy_config else {}
    facts = [
        ["Strategy", f"{text(run.strategy)} version {text(run.strategy_version)}"],
        ["Strategy config", html.escape(str(config)) if config else '<span class="muted">defaults</span>'],
        ["Subnets", text(_netuids(run.netuids))],
        ["Range", _range(run, times)],
        ["Order size (TAO)", tao(run.order_size_rao)],
        ["Execution model", text(run.execution_model)],
        ["Spec version", text(run.spec_version)],
        ["Fidelity", text(run.fidelity_label)],
        ["Run key", f"<code>{html.escape(run.run_key or '')}</code>"],
        ["Code commit", text(run.code_commit)],
        ["Started", when(run.started_at)],
        ["Completed", when(run.completed_at)],
    ]
    parts.append(table(["Field", "Value"], facts))
    parts.append(f'<p class="note">{html.escape(run.statement)}</p>')
    body = "".join(parts)
    out = [section(f"Run {run.id}", body)]
    out.append(section("Portfolio equity", _curve(points), "TAO equity at each decision point: cash plus alpha at the stored spot price."))
    out.append(section("Trade history", _orders(orders) or '<p class="muted">No orders.</p>', "Fills use the stored runtime quote at the decision block, for exactly the order size."))
    metric_rows = []
    for name, label, kind in METRIC_LABELS:
        if name not in values:
            continue
        metric_rows.append([html.escape(label), _format(values[name], kind)])
    note = "Sharpe and Sortino stay empty until btbs.risk_free_per_period is set. Win rate and profit factor need a closed trade."
    out.append(section("Performance", table(["Metric", "Value"], metric_rows, numeric={1}) or '<p class="muted">No metrics stored.</p>', note))
    out.append(section("Errors and data limitations", _limitations(notes, stored)))
    return "".join(out)


def _orders(orders: list[dict]) -> str:
    rows = []
    for order in orders:
        fill = order["fills"][0] if order["fills"] else {}
        rows.append(
            [
                text(order["action"]),
                badge(order["status"], "ok" if order["status"] == "filled" else "warn"),
                text(order["netuid"]),
                f"{order['as_of_block']:,}",
                when(datetime.fromisoformat(order["as_of"]) if order["as_of"] else None),
                tao(_int(fill.get("tao_rao"))),
                tao(_int(fill.get("quantity_rao"))),
                _fee(fill),
                tao(_int(fill.get("price_rao"))),
                tao(_int(fill.get("spot_rao"))),
                tao(_int(fill.get("cost_vs_spot_rao"))),
                text(order["rejection_reason"]) if order["rejection_reason"] else html.escape(order["explanation"] or ""),
            ]
        )
    return table(
        ["Action", "Status", "Netuid", "Block", "Time", "TAO", "Alpha", "Fee", "Price (TAO/alpha)", "Spot", "Cost vs spot (TAO)", "Reason"],
        rows,
        numeric={5, 6, 7, 8, 9, 10},
        scroll=True,
    )


def _fee(fill: dict) -> str:
    if not fill or fill.get("fee_rao") is None:
        return '<span class="muted">withheld</span>'
    return f"{tao(_int(fill['fee_rao']))} {html.escape(fill.get('fee_asset') or '')}"


def _limitations(notes: list, stored: list) -> str:
    rows = [[badge(note.code, "warn"), html.escape(note.detail)] for note in notes]
    for manifest in stored:
        coverage = manifest.coverage or {}
        decisions = coverage.get("decisions") or {}
        if decisions:
            summary = ", ".join(f"{key} × {value}" for key, value in sorted(decisions.items()))
            rows.append([badge("decisions"), html.escape(summary)])
        rows.append(
            [
                badge("coverage"),
                html.escape(
                    f"{coverage.get('blocks', 0)} blocks, {coverage.get('decision_points', 0)} decision points, "
                    f"specs {coverage.get('specs', [])}, dataset {manifest.dataset_version}"
                ),
            ]
        )
    rows.append([badge("model"), "Fills assume the order is first in the next block, against the state after the decision block. Other trades in that block are not modeled."])
    rows.append([badge("model"), "USD values stay empty: no TAO/USD rows are stored."])
    return table(["Code", "Detail"], rows)


def _comparison(session: Session, ids: list[int]) -> str:
    runs = [run for run in (run_row(session, run_id) for run_id in ids) if run is not None]
    if len(runs) < 2:
        return section("Performance comparison", '<p class="muted">Select at least two stored runs to compare.</p>')
    values = metric_values(session, [run.id for run in runs])
    controls = {(run.from_block, run.to_block, tuple(run.netuids or ()), run.initial_capital_rao, run.order_size_rao) for run in runs}
    note = (
        "These runs share range, subnets, capital, and order size."
        if len(controls) == 1
        else "These runs differ in range, subnets, capital, or order size, so the rows are not like-for-like."
    )
    rows = []
    for run in runs:
        metric = values.get(run.id, {})
        rows.append(
            [
                f'<a href="/btbs?run={run.id}">{run.id}</a>',
                text(run.strategy),
                badge(run.status, STATUS_TONES.get(run.status, "")),
                tao(run.final_value_rao),
                _signed_tao(run.net_pnl_rao),
                _pct(run.total_return),
                tao(_int(metric.get("max_drawdown_tao_rao"))),
                _pct(metric.get("win_rate")),
                _ratio(metric.get("profit_factor")),
                tao(_int(metric.get("fees_tao_rao"))),
            ]
        )
    body = table(
        ["Run", "Strategy", "Status", "Final value", "Net P&L", "Return", "Max drawdown", "Win rate", "Profit factor", "Fees"],
        rows,
        numeric={3, 4, 5, 6, 7, 8, 9},
    )
    return section("Performance comparison", body, note + " Rows keep the order you selected; they are not ranked.")


def _curve(points: list) -> str:
    values = [(index, None if point.tao_equity_rao is None else int(point.tao_equity_rao)) for index, point in enumerate(points)]
    known = [value for _index, value in values if value is not None]
    if len(known) < 2:
        return '<p class="muted">Fewer than two equity points are stored.</p>'
    low, high = min(known), max(known)
    span = high - low or 1
    width, height = 720, 180
    step = width / max(len(values) - 1, 1)
    segments: list[list[str]] = [[]]
    for index, value in values:
        if value is None:
            segments.append([])
            continue
        x = index * step
        y = height - 10 - (value - low) * (height - 20) / span
        segments[-1].append(f"{x:.1f},{y:.1f}")
    lines = "".join(
        f'<polyline fill="none" stroke="#2457c5" stroke-width="2" vector-effect="non-scaling-stroke" points="{" ".join(segment)}"/>'
        for segment in segments
        if len(segment) > 1
    )
    first, last = points[0], points[-1]
    svg = (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" preserveAspectRatio="none" role="img" aria-label="Equity curve">'
        f'<rect width="{width}" height="{height}" fill="#f8f9fb"/>{lines}</svg>'
    )
    legend = (
        f'<p class="note">High {tao(high)} TAO, low {tao(low)} TAO. '
        f"From {when(first.as_of)} to {when(last.as_of)}, {len(points)} points.</p>"
    )
    return svg + legend


def _range(run, times: dict) -> str:
    if run.from_block is None or run.to_block is None:
        return '<span class="muted">withheld</span>'
    return f"{run.from_block:,} – {run.to_block:,}<br>{when(times.get(run.from_block))} – {when(times.get(run.to_block))}"


def _netuids(value) -> str | None:
    if not value:
        return None
    return ", ".join(str(item) for item in value)


def _signed_tao(rao) -> str:
    if rao is None:
        return '<span class="muted">withheld</span>'
    amount = Decimal(rao)
    sign = "+" if amount > 0 else ""
    return f"{sign}{tao(amount)}"


def _pct(value) -> str:
    if value is None:
        return '<span class="muted">withheld</span>'
    return decimal(Decimal(value) * 100, 4) + "%"


def _ratio(value) -> str:
    if value is None:
        return '<span class="muted">withheld</span>'
    return decimal(Decimal(value), 4, signed=False)


def _format(value, kind: str) -> str:
    if kind == "tao":
        return _signed_tao(_int(value))
    if kind == "pct":
        return _pct(value)
    if kind == "int":
        return text(None if value is None else f"{int(value):,}")
    return _ratio(value)


def _int(value) -> int | None:
    return None if value is None else int(Decimal(value))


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
