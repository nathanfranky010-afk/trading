"""Read-only BTBS page. The stored rows are simulations; runs start from the btis-backtest command."""

from __future__ import annotations

import html
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.api.btbs_read import (
    block_times,
    equity,
    folds,
    list_runs,
    manifests,
    metric_values,
    positions,
    regime_count,
    research_comparisons,
    research_datasets,
    research_hypotheses,
    run_row,
    strategies,
    strategy_snapshot,
    tao_reserve,
    trades,
    trials,
    warnings,
    allocation_methods,
    experiment_attributions,
    paper_experiments,
    portfolio_proposals,
    portfolio_versions,
    portfolio_weights,
    rebalance_decisions,
    strategy_candidates,
    monitoring_actions,
    monitoring_baselines,
    monitoring_drift,
    monitoring_evaluations,
    monitoring_lifecycles,
    monitoring_quality,
    open_incidents,
    certification_requirements,
    certification_results,
    operations,
    portfolio_intelligence,
    stress,
    regime,
    orchestration,
    release,
    learning,
    agents,
    quality,
    observability,
    disaster,
    security_assurance,
    performance,
    release_engineering,
    historical_data,
    execution_simulation,
    portfolio_construction,
    allocation_monitoring,
    research_lifecycle,
    integration,
    service_reliability,
    security_acceptance,
    release_candidate,
    project_closure,
)
from app.backtesting.metrics import exposure_ratio, spot_round_trip_return
from app.backtesting.robustness import DRAWS, describe
from app.api.layout import badge, decimal, page, section, state_block, table, tao, text, when

DATA_CODES = frozenset({
    "no_strategy_checkpoint",
    "beyond_ingestion",
    "no_ingestion_checkpoint",
    "range_not_stored",
    "missing_block",
    "unsupported_spec",
    "missing_spot",
    "missing_fee",
    "missing_reserve",
    "missing_pool",
    "no_decision_points",
    "reversed_range",
    "quote_unavailable",
})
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
    ("volatility", "Return volatility per decision", "pct"),
    ("sharpe", "Sharpe per decision, not annualized", "ratio"),
    ("sortino", "Sortino per decision, not annualized", "ratio"),
    ("win_rate", "Win rate", "pct"),
    ("profit_factor", "Profit factor", "ratio"),
    ("expectancy_tao_rao", "Expectancy per trade (TAO)", "tao"),
    ("fees_tao_rao", "Fees (TAO)", "tao"),
    ("turnover", "Turnover", "ratio"),
    ("exposure", "Exposure", "ratio"),
    ("holding_blocks", "Mean holding (blocks)", "int"),
    ("tail_loss_tao_rao", "Worst closed trade (TAO)", "tao"),
    ("cash_excess_return", "Excess over holding TAO", "pct"),
    ("rejected_orders", "Rejected orders", "int"),
)


def run_state(status: str, error: str | None, filled: int) -> tuple[str, str] | None:
    """The explicit Simulations state, or None when the run completed with a fill."""
    if status == "failed":
        codes = [part.strip() for part in (error or "").split(",") if part.strip()]
        if codes and all(_data_code(code) for code in codes):
            return "insufficient_data", error or "The stored history cannot support this run."
        return "failed", error or "The run failed without a recorded reason."
    if status == "completed" and filled == 0:
        return "completed_no_trades", "The run finished and stored no fill."
    return None


def _data_code(code: str) -> bool:
    return code in DATA_CODES or code.startswith("no_lifecycle:") or code.startswith("root_not_amm:")


def render_btbs(
    session: Session,
    *,
    run_id: int | None = None,
    strategy: str | None = None,
    status: str | None = None,
    netuid: int | None = None,
    started_from: datetime | None = None,
    started_to: datetime | None = None,
    compare: list[int] | None = None,
) -> tuple[int, str]:
    parts = ['<p class="note">Stored simulations. Not trading instructions. execution_enabled stays false.</p>']
    runs, _nxt = list_runs(
        session,
        limit=50,
        cursor_id=None,
        started_from=started_from,
        started_to=started_to,
        strategy=strategy,
        status=status,
        netuid=netuid,
    )
    filtered = bool(strategy or status or netuid is not None or started_from or started_to)
    parts.append(_filters(session, strategy, status, netuid, started_from, started_to))
    if not runs and not filtered:
        parts.append(
            section(
                "Run history",
                state_block(200, "no_runs", "No simulation has been stored in this database.")
                + '<p class="muted">No stored runs.</p>'
                "<p>Runs are started from the command line and stored in the research database. "
                "This page does not start or change runs.</p>"
                f"<pre>{html.escape(START_COMMAND)}</pre>",
            )
        )
    elif not runs:
        parts.append(section("Run history", '<p class="muted">No run matches these filters.</p>'))
    else:
        parts.append(_history(session, runs))
    parts.append(_experiment(session))
    parts.append(_portfolio(session))
    parts.append(_monitor(session))
    parts.append(_certification(session))
    parts.append(_operations(session))
    parts.append(_intelligence(session))
    parts.append(_stress(session))
    parts.append(_regime(session))
    parts.append(_orchestration(session))
    parts.append(_release(session))
    parts.append(_learning(session))
    parts.append(_agents(session))
    parts.append(_quality(session))
    parts.append(_observability(session))
    parts.append(_disaster(session))
    parts.append(_security(session))
    parts.append(_performance(session))
    parts.append(_release_engineering(session))
    parts.append(_historical_data(session))
    parts.append(_execution_simulation(session))
    parts.append(_portfolio_construction(session))
    parts.append(_allocation_monitoring(session))
    parts.append(_research_lifecycle(session))
    parts.append(_integration(session))
    parts.append(_service_reliability(session))
    parts.append(_security_acceptance(session))
    parts.append(_release_candidate(session))
    parts.append(_project_closure(session))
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


def _filters(
    session: Session,
    strategy: str | None,
    status: str | None,
    netuid: int | None,
    started_from: datetime | None,
    started_to: datetime | None,
) -> str:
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
        f'<label>From<input name="from" value="{_stamp(started_from)}"></label>'
        f'<label>To<input name="to" value="{_stamp(started_to)}"></label>'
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
    filled = sum(1 for order in orders if order["status"] == "filled")
    if run.status == "running":
        parts.append(state_block(202, "running", "The run has not finished. Refresh to see its result."))
    else:
        state = run_state(run.status, run.error, filled)
        if state is not None:
            code_name, message = state
            parts.append(state_block(422 if code_name != "completed_no_trades" else 200, code_name, message))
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
        (_ratio(sharpe) if sharpe is not None else '<span class="muted">not computed</span>', "Sharpe per decision"),
        (_pct(values.get("win_rate")), "Win rate"),
        (_ratio(values.get("profit_factor")), "Profit factor"),
        (str(filled), "Filled orders"),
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
        ["Config hash", f"<code>{html.escape(run.config_hash or '')}</code>" if run.config_hash else '<span class="muted">withheld</span>'],
        ["Seed", text(None if run.seed is None else str(run.seed))],
        ["Dataset", text(_dataset(stored))],
        ["Quote policy", text(_quote_policy(strategy_snapshot(session, run.id)))],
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
    out.append(section("Drawdown", _drawdown_curve(points), "Drop from the peak equity so far, in TAO, at each stored point."))
    out.append(section("Trade history", _orders(orders) or '<p class="muted">No orders.</p>', "Fills use the stored runtime quote at the decision block, for exactly the order size."))
    metric_rows = []
    for name, label, kind in METRIC_LABELS:
        if name not in values:
            continue
        metric_rows.append([html.escape(label), _format(values[name], kind)])
    note = (
        "Sharpe and Sortino are the mean decision return minus btbs.risk_free_per_period, divided by the sample standard deviation. "
        "They are not annualized, and they stay empty while that rate is unset. "
        "Profit factor stays empty when every closed trade is a gain. Win rate and profit factor need a closed trade."
    )
    out.append(section("Performance", table(["Metric", "Value"], metric_rows, numeric={1}) or '<p class="muted">No metrics stored.</p>', note))
    out.append(section("Sample and benchmarks", _benchmarks(run, points, orders, values.get("total_return"))))
    out.append(section("Robustness", _robustness(session, run, orders, values)))
    out.append(section("Errors and data limitations", _limitations(notes, stored)))
    out.append(section("Walk-forward", _folds(session, run.id), "Parameters frozen before the test segment. An empty test P&L was not observed."))
    out.append(section("Parameter search", _trials(session, run.id), "Scores are from the training window. The holdout score stays empty."))
    return "".join(out)


def _experiment(session: Session) -> str:
    datasets = research_datasets(session)
    hypotheses = research_hypotheses(session)
    compared = research_comparisons(session)
    if not datasets and not hypotheses and not compared:
        return section("Research", '<p class="muted">No stored experiment.</p>')
    parts = []
    if datasets:
        parts.append(
            table(
                ["Status", "From", "To", "Checkpoint", "Rejection"],
                [
                    [text(row.status), text(row.from_block), text(row.to_block), text(row.checkpoint_block), text(row.rejection)]
                    for row in datasets
                ],
            )
        )
    else:
        parts.append('<p class="muted">No stored dataset.</p>')
    if hypotheses:
        parts.append(
            table(
                ["Rule", "State", "Reason"],
                [[text(row.name), text(row.state), text(row.blocked_reason)] for row in hypotheses],
            )
        )
    else:
        parts.append('<p class="muted">No stored hypothesis.</p>')
    if compared:
        parts.append(
            table(
                ["Rules", "Window", "Capital (TAO)", "Model"],
                [
                    [
                        text(", ".join(row.names)),
                        text(f"{row.from_block}–{row.to_block}"),
                        tao(row.initial_capital_rao),
                        text(row.execution_model),
                    ]
                    for row in compared
                ],
            )
        )
        for row in compared:
            parts.append(
                table(
                    ["Left", "Right", "Return difference"],
                    [
                        [text(pair.get("left")), text(pair.get("right")), text(pair.get("return_diff"))]
                        for pair in row.pairs
                    ],
                )
            )
    else:
        parts.append('<p class="muted">No stored comparison.</p>')
    return section("Research", "".join(parts), "Stored research rows. A missing return stays empty. This page does not start a search.")


def _portfolio(session: Session) -> str:
    candidates = strategy_candidates(session)
    versions = portfolio_versions(session)
    weights = portfolio_weights(session)
    methods = allocation_methods(session)
    proposals = portfolio_proposals(session)
    rebalances = rebalance_decisions(session)
    experiments = paper_experiments(session)
    attributions = experiment_attributions(session)
    if not any((candidates, versions, weights, methods, proposals, rebalances, experiments, attributions)):
        return section("Portfolio", '<p class="muted">No stored portfolio.</p>')
    parts = [
        table(
            ["Rule", "Decision", "Reason"],
            [[text(row.hypothesis_name), text(row.decision), text(row.reason)] for row in candidates],
        )
        if candidates
        else '<p class="muted">No stored candidate.</p>',
        table(
            ["Policy", "Capital (TAO)", "Cash (TAO)", "Checkpoint"],
            [
                [text(row.policy_version), tao(row.initial_capital_rao), tao(row.cash_rao), text(row.checkpoint_block)]
                for row in versions
            ],
        )
        if versions
        else '<p class="muted">No stored book.</p>',
        table(
            ["Name", "Basis points", "Amount (TAO)"],
            [[text(row.name), text(row.basis_points), tao(row.amount_rao)] for row in weights],
        )
        if weights
        else '<p class="muted">No stored weight.</p>',
        table(
            ["Method", "Status", "Holdout scored"],
            [[text(row.method), text(row.status), text(row.holdout_scored)] for row in methods],
        )
        if methods
        else '<p class="muted">No stored method.</p>',
        table(
            ["Verdict", "Reason"],
            [[text(row.verdict), text(row.reason)] for row in proposals],
        )
        if proposals
        else '<p class="muted">No stored proposal.</p>',
        table(
            ["Decision", "Trades", "Fee (TAO)"],
            [[text(row.decision), text(row.trade_count), tao(row.fee_rao)] for row in rebalances],
        )
        if rebalances
        else '<p class="muted">No stored rebalance.</p>',
        table(
            ["State", "Reason"],
            [[text(row.state), text(row.reason)] for row in experiments],
        )
        if experiments
        else '<p class="muted">No stored paper experiment.</p>',
        table(
            ["Closed trades", "Net P&L (TAO)", "Sharpe", "Cash basis points"],
            [
                [text(row.closed_trades), tao(row.net_pnl_rao), text(row.sharpe), text(row.cash_basis_points)]
                for row in attributions
            ],
        )
        if attributions
        else '<p class="muted">No stored attribution.</p>',
    ]
    return section("Portfolio", "".join(parts), "Stored portfolio rows. A missing return stays empty. This page does not open an account.")


def _monitor(session: Session) -> str:
    baselines = monitoring_baselines(session)
    evaluations = monitoring_evaluations(session)
    drifts = monitoring_drift(session)
    quality = monitoring_quality(session)
    actions = monitoring_actions(session)
    lifecycles = monitoring_lifecycles(session)
    incidents = open_incidents(session)
    if not any((baselines, evaluations, drifts, quality, actions, lifecycles, incidents)):
        return section("Monitor", '<p class="muted">No stored monitor.</p>')
    parts = [
        table(
            ["Rule", "Status", "Reference P&L (TAO)"],
            [[text(row.hypothesis_name), text(row.status), tao(row.reference_pnl_rao)] for row in baselines],
        )
        if baselines
        else '<p class="muted">No stored baseline.</p>',
        table(
            ["Status", "Net P&L (TAO)", "Sharpe"],
            [[text(row.status), tao(row.net_pnl_rao), text(row.sharpe)] for row in evaluations],
        )
        if evaluations
        else '<p class="muted">No stored evaluation.</p>',
        table(
            ["Status", "Closed trades"],
            [[text(row.status), text(row.closed_trades)] for row in drifts],
        )
        if drifts
        else '<p class="muted">No stored drift.</p>',
        table(
            ["Status", "Regime", "Lag"],
            [[text(row.status), text(row.regime_label), text(row.lag_blocks)] for row in quality],
        )
        if quality
        else '<p class="muted">No stored quality reading.</p>',
        table(
            ["Action", "Verdict", "Reason"],
            [[text(row.action), text(row.verdict), text(row.btrs_reason)] for row in actions],
        )
        if actions
        else '<p class="muted">No stored action.</p>',
        table(
            ["Rule", "State"],
            [[text(row.hypothesis_name), text(row.state)] for row in lifecycles],
        )
        if lifecycles
        else '<p class="muted">No stored lifecycle.</p>',
        table(
            ["Incident", "State"],
            [[text(row.name), text(row.state)] for row in incidents],
        )
        if incidents
        else '<p class="muted">No open incident.</p>',
    ]
    return section("Monitor", "".join(parts), "Stored monitoring rows. A missing return stays empty. This page does not change exposure.")


def _certification(session: Session) -> str:
    requirements = {row.id: row for row in certification_requirements(session)}
    results = certification_results(session)
    if not results:
        return section("Certification", '<p class="muted">No stored certification.</p>')
    return section(
        "Certification",
        table(
            ["Requirement", "State", "Evidence"],
            [
                [text(requirements[row.requirement_id].code), text(row.state), text(row.evidence)]
                for row in results
                if row.requirement_id in requirements
            ],
        ),
        "Stored certification rows. A missing measurement stays empty. This page does not open an account.",
    )


def _operations(session: Session) -> str:
    rows = operations(session)
    if not rows:
        return section("Operations", '<p class="muted">No stored operations.</p>')
    return section(
        "Operations",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored operational rows. A missing measurement stays empty. This page does not change a strategy.",
    )


def _intelligence(session: Session) -> str:
    rows = portfolio_intelligence(session)
    if not rows:
        return section("Portfolio intelligence", '<p class="muted">No stored portfolio intelligence.</p>')
    return section(
        "Portfolio intelligence",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored portfolio rows. A missing measurement stays empty. This page does not open an account.",
    )


def _stress(session: Session) -> str:
    rows = stress(session)
    if not rows:
        return section("Stress", '<p class="muted">No stored stress.</p>')
    return section(
        "Stress",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored stress rows. A missing measurement stays empty. This page does not open an account.",
    )


def _regime(session: Session) -> str:
    rows = regime(session)
    if not rows:
        return section("Regime", '<p class="muted">No stored regime.</p>')
    return section(
        "Regime",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored regime rows. A missing measurement stays empty. This page does not open an account.",
    )


def _project_closure(session: Session) -> str:
    rows = project_closure(session)
    if not rows:
        return section("Project closure", '<p class="muted">No stored project closure.</p>')
    return section(
        "Project closure",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored project-closure rows. A missing review stays empty. This page does not close the project.",
    )


def _release_candidate(session: Session) -> str:
    rows = release_candidate(session)
    if not rows:
        return section("Release candidate", '<p class="muted">No stored release candidate.</p>')
    return section(
        "Release candidate",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored release-candidate rows. A missing review stays empty. This page does not accept the candidate.",
    )


def _security_acceptance(session: Session) -> str:
    rows = security_acceptance(session)
    if not rows:
        return section("Security acceptance", '<p class="muted">No stored security acceptance.</p>')
    return section(
        "Security acceptance",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored security-acceptance rows. A missing review stays empty. This page does not certify security.",
    )


def _service_reliability(session: Session) -> str:
    rows = service_reliability(session)
    if not rows:
        return section("Operational reliability", '<p class="muted">No stored operational reliability.</p>')
    return section(
        "Operational reliability",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored operational-reliability rows. A missing objective stays empty. This page does not certify operations.",
    )


def _integration(session: Session) -> str:
    rows = integration(session)
    if not rows:
        return section("Integration", '<p class="muted">No stored integration.</p>')
    return section(
        "Integration",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored integration rows. A missing join stays empty. This page does not certify operations.",
    )


def _research_lifecycle(session: Session) -> str:
    rows = research_lifecycle(session)
    if not rows:
        return section("Research lifecycle", '<p class="muted">No stored research lifecycle.</p>')
    return section(
        "Research lifecycle",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored research-lifecycle rows. A missing hypothesis stays empty. This page does not certify a lifecycle.",
    )


def _allocation_monitoring(session: Session) -> str:
    rows = allocation_monitoring(session)
    if not rows:
        return section("Allocation monitoring", '<p class="muted">No stored allocation monitoring.</p>')
    return section(
        "Allocation monitoring",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored allocation-monitoring rows. A missing sample stays empty. This page does not certify a monitor.",
    )


def _portfolio_construction(session: Session) -> str:
    rows = portfolio_construction(session)
    if not rows:
        return section("Portfolio construction", '<p class="muted">No stored portfolio construction.</p>')
    return section(
        "Portfolio construction",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored portfolio-construction rows. A missing weight stays empty. This page does not certify a portfolio.",
    )


def _execution_simulation(session: Session) -> str:
    rows = execution_simulation(session)
    if not rows:
        return section("Execution simulation", '<p class="muted">No stored execution simulation.</p>')
    return section(
        "Execution simulation",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored execution-simulation rows. A missing quote stays empty. This page does not certify a strategy.",
    )


def _historical_data(session: Session) -> str:
    rows = historical_data(session)
    if not rows:
        return section("Historical data", '<p class="muted">No stored historical data.</p>')
    return section(
        "Historical data",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored historical-data rows. A missing observation stays empty. This page does not certify a dataset.",
    )


def _release_engineering(session: Session) -> str:
    rows = release_engineering(session)
    if not rows:
        return section("Release engineering", '<p class="muted">No stored release engineering.</p>')
    return section(
        "Release engineering",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored release rows. A missing artifact stays empty. This page does not deploy or open an account.",
    )


def _performance(session: Session) -> str:
    rows = performance(session)
    if not rows:
        return section("Performance", '<p class="muted">No stored performance engineering.</p>')
    return section(
        "Performance",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored performance rows. A missing measurement stays empty. This page does not open an account.",
    )


def _security(session: Session) -> str:
    rows = security_assurance(session)
    if not rows:
        return section("Security assurance", '<p class="muted">No stored security assurance.</p>')
    return section(
        "Security assurance",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored security-assurance rows. A missing measurement stays empty. This page does not open an account.",
    )


def _disaster(session: Session) -> str:
    rows = disaster(session)
    if not rows:
        return section("Disaster recovery", '<p class="muted">No stored disaster recovery.</p>')
    return section(
        "Disaster recovery",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored disaster-recovery rows. A missing measurement stays empty. This page does not open an account.",
    )


def _observability(session: Session) -> str:
    rows = observability(session)
    if not rows:
        return section("Observability", '<p class="muted">No stored observability.</p>')
    return section(
        "Observability",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored observability rows. A missing measurement stays empty. This page does not open an account.",
    )


def _quality(session: Session) -> str:
    rows = quality(session)
    if not rows:
        return section("Quality assurance", '<p class="muted">No stored quality assurance.</p>')
    return section(
        "Quality assurance",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored quality-assurance rows. A missing measurement stays empty. This page does not open an account.",
    )


def _agents(session: Session) -> str:
    rows = agents(session)
    if not rows:
        return section("Agents", '<p class="muted">No stored research agent.</p>')
    return section(
        "Agents",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored research agent rows. A missing measurement stays empty. This page does not open an account.",
    )


def _learning(session: Session) -> str:
    rows = learning(session)
    if not rows:
        return section("Learning", '<p class="muted">No stored learning.</p>')
    return section(
        "Learning",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored learning rows. A missing measurement stays empty. This page does not open an account.",
    )


def _release(session: Session) -> str:
    rows = release(session)
    if not rows:
        return section("Release", '<p class="muted">No stored paper release.</p>')
    return section(
        "Release",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored release rows. A missing measurement stays empty. This page does not open an account.",
    )


def _orchestration(session: Session) -> str:
    rows = orchestration(session)
    if not rows:
        return section("Research orchestration", '<p class="muted">No stored research campaign.</p>')
    return section(
        "Research orchestration",
        table(
            ["Record", "State", "Evidence"],
            [[text(kind), text(state), text(evidence)] for kind, state, evidence in rows],
        ),
        "Stored research rows. A missing measurement stays empty. This page does not open an account.",
    )


def _folds(session: Session, run_id: int) -> str:
    rows = folds(session, run_id)
    if not rows:
        return '<p class="muted">No stored fold.</p>'
    return table(
        ["Fold", "Train", "Test", "Purged", "Fast EMA", "Slow EMA", "Test P&L (TAO)"],
        [
            [
                text(row.fold_index),
                text(f"{row.train_start_block}–{row.train_end_block}"),
                text(f"{row.test_start_block}–{row.test_end_block}"),
                text(", ".join(str(block) for block in row.parameters.get("purged_blocks", [])) or None),
                text(row.parameters.get("ema_fast")),
                text(row.parameters.get("ema_slow")),
                tao(row.parameters.get("test_pnl_tao_rao")),
            ]
            for row in rows
        ],
    )


def _trials(session: Session, run_id: int) -> str:
    rows = trials(session, run_id)
    if not rows:
        return '<p class="muted">No stored trial.</p>'
    return table(
        ["Trial", "Status", "Training score", "Holdout score"],
        [
            [
                text(row.trial_index),
                "failed" if row.failed else "completed",
                text(None if row.outcome is None else row.outcome.get("score")),
                text(None if row.outcome is None else row.outcome.get("holdout_score")),
            ]
            for row in rows
        ],
    )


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


def _stamp(moment: datetime | None) -> str:
    if moment is None:
        return ""
    return html.escape(moment.isoformat(timespec="minutes"))


def _dataset(stored: list) -> str | None:
    if not stored:
        return None
    return stored[0].dataset_version


def _quote_policy(snapshot: dict) -> str | None:
    settings = snapshot.get("settings")
    if not isinstance(settings, dict):
        return None
    policy = settings.get("quote_policy")
    return policy if isinstance(policy, str) else None


def _drawdown_curve(points: list) -> str:
    drops: list[int] = []
    peak: int | None = None
    for point in points:
        if point.tao_equity_rao is None:
            return '<p class="muted">A missing equity point withholds the drawdown curve.</p>'
        value = int(point.tao_equity_rao)
        peak = value if peak is None or value > peak else peak
        drops.append(peak - value)
    if len(drops) < 2:
        return '<p class="muted">Fewer than two equity points are stored.</p>'
    if max(drops) == 0:
        return '<p class="muted">Drawdown is 0 at every stored point.</p>'
    width, height = 720, 120
    span = max(drops)
    step = width / max(len(drops) - 1, 1)
    coords = " ".join(f"{index * step:.1f},{10 + drop * (height - 20) / span:.1f}" for index, drop in enumerate(drops))
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" preserveAspectRatio="none" role="img" aria-label="Drawdown curve">'
        f'<rect width="{width}" height="{height}" fill="#f8f9fb"/>'
        f'<polyline fill="none" stroke="#9a6700" stroke-width="2" vector-effect="non-scaling-stroke" points="{coords}"/></svg>'
    )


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


def _benchmarks(run, points, orders, total_return) -> str:
    sample = None if len(points) < 2 else len(points) - 1
    span = None
    if len(points) >= 2 and points[0].block_number is not None and points[-1].block_number is not None:
        span = int(points[-1].block_number) - int(points[0].block_number)
    trip = _one_round_trip(orders)
    spot_return = None
    hold = None
    if trip is not None:
        buy, sell = trip
        buy_fill, sell_fill = buy["fills"][0], sell["fills"][0]
        spot_return = spot_round_trip_return(
            _int(run.initial_capital_rao),
            _int(buy_fill.get("tao_rao")),
            _int(buy_fill.get("spot_rao")),
            _int(sell_fill.get("spot_rao")),
        )
        if buy.get("as_of_block") is not None and sell.get("as_of_block") is not None:
            hold = int(sell["as_of_block"]) - int(buy["as_of_block"])
    excess_spot = None if total_return is None or spot_return is None else Decimal(total_return) - spot_return
    rows = [
        ["Decision returns", text(None if sample is None else f"{sample:,}")],
        ["Holding TAO", _pct(0 if total_return is not None else None)],
        ["Excess over holding TAO", _pct(total_return)],
        ["Spot round trip", _pct(spot_return)],
        ["Excess over the spot round trip", _pct(excess_spot)],
        ["Round trip / equity span", _ratio(exposure_ratio(hold, span))],
    ]
    note = (
        "Holding TAO earns 0 over these blocks. The spot round trip marks the filled TAO size at the entry spot and the exit spot. "
        "It charges no fee and does not use the runtime quote. One round trip is required; otherwise those rows stay withheld."
    )
    return table(["Benchmark", "Value"], rows, numeric={1}) + f'<p class="note">{html.escape(note)}</p>'


def _robustness(session: Session, run, orders: list[dict], values: dict) -> str:
    closed = [
        row
        for row in positions(session, run.id)
        if row.quantity_rao is not None and int(row.quantity_rao) == 0 and row.realized_pnl_rao is not None
    ]
    pnls = tuple(int(row.realized_pnl_rao) for row in closed)
    buy = next((order for order in orders if order["action"] == "BUY" and order["status"] == "filled" and order["fills"]), None)
    notional = _int(buy["fills"][0].get("tao_rao")) if buy is not None else None
    reserve = None
    regimes = None
    if buy is not None and buy.get("lifecycle_id") is not None and buy.get("as_of_block") is not None:
        reserve = tao_reserve(session, int(buy["lifecycle_id"]), int(buy["as_of_block"]))
        if run.from_block is not None and run.to_block is not None:
            regimes = regime_count(session, int(buy["lifecycle_id"]), int(run.from_block), int(run.to_block))
    paired = ((notional, pnls[0]),) if len(pnls) == 1 and notional is not None else ()
    report = describe(
        pnls,
        initial_tao_rao=int(run.initial_capital_rao or 0),
        extra_fee_tao_rao=_int(values.get("fees_tao_rao")),
        trades=paired,
        reserve_tao_rao=reserve,
    )
    names = {order.get("lifecycle_id"): order.get("netuid") for order in orders}
    subnet_rows = [
        [text(names.get(row.lifecycle_id)), _signed_tao(row.realized_pnl_rao)]
        for row in closed
    ]
    if len(pnls) < 2:
        walk = "Withheld. One closed trade has no train segment and no test segment. This run selected no parameter."
    else:
        walk = "Withheld. The stored run did not search parameters, so walk-forward selection is not applied after the fact."
    if report.distinct_paths is None:
        reshuffle = "Withheld. There is no closed trade to reshuffle."
    elif report.distinct_paths == 1:
        reshuffle = f"{DRAWS} paths, all the same. The drawdown on that path is {tao(report.path_drawdown_tao_rao)}."
    else:
        reshuffle = f"{DRAWS} paths, {report.distinct_paths} distinct. A single drawdown is withheld because the paths differ."
    if reserve is None:
        liquidity = "Withheld. No TAO reserve is stored at the fill."
    elif report.reserve_ending_tao_rao is None:
        liquidity = "Withheld. The order is larger than the stored TAO reserve."
    else:
        liquidity = f"The order fits in the stored reserve of {tao(reserve)}. The ending stays {tao(report.reserve_ending_tao_rao)}."
    rows = [
        ["Closed trades", text(f"{report.closed_trades:,}")],
        ["Walk-forward", html.escape(walk)],
        ["Reshuffle", reshuffle if report.distinct_paths == 1 else html.escape(reshuffle)],
        ["Ending if the recorded fee is charged again", tao(report.fee_haircut_ending_tao_rao)],
        ["Reserve", liquidity if reserve is not None and report.reserve_ending_tao_rao is not None else html.escape(liquidity)],
        ["Regimes in the range", text("0" if regimes == 0 else None if regimes is None else f"{regimes:,}")],
        ["Execution delay", "Withheld. A later block needs another runtime quote, and none was requested."],
    ]
    body = table(["Check", "Result"], rows)
    if subnet_rows:
        body += table(["Netuid", "Realized P&L (TAO)"], subnet_rows, numeric={1})
    return body + f'<p class="note">{html.escape(report.note)}</p>'


def _one_round_trip(orders: list[dict]) -> tuple[dict, dict] | None:
    buys = [order for order in orders if order["action"] == "BUY" and order["status"] == "filled" and order["fills"]]
    sells = [order for order in orders if order["action"] == "SELL" and order["status"] == "filled" and order["fills"]]
    if len(buys) != 1 or len(sells) != 1:
        return None
    return buys[0], sells[0]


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
