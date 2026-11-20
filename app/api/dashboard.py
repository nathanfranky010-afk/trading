"""Server-rendered research pages. Filters are GET. No transaction control is rendered."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.pipeline import INGESTION, STATUSES as FAILURE_STATES, latest_status
from app.blockchain.spec_gate import SUPPORTED_SPECS
from app.database.models import (
    CapitalFlow,
    CollectionCheckpoint,
    LiquidityEstimate,
    MarketAnomaly,
    MarketCandle,
    MarketOverview,
    MarketRegime,
    OpportunityScore,
    Subnet,
    SubnetAnalysisSnapshot,
    SubnetCorrelation,
    SubnetLifecycle,
    WhaleEvent,
)

RESEARCH_LABEL = "Research signals. Not trading instructions."
STREAMS = {
    "overview": "analytics_market_overviews",
    "flows": "analytics_flows",
    "whales": "analytics_whales",
    "liquidity": "analytics_liquidity",
    "correlations": "analytics_correlations",
    "regimes": "analytics_regimes",
    "scores": "analytics_scores",
    "candles": "analytics_candles",
    "anomalies": "analytics_anomalies",
}
PASS_STREAMS = (
    "analytics_market_overviews",
    "analytics_subnet_analysis",
    "analytics_trades",
    "analytics_candles",
    "analytics_flows",
    "analytics_whales",
    "analytics_anomalies",
)


PENDING_METHODS = {
    STREAMS["scores"]: "No approved method turns raw measurements into 0–100 factor scores. No pass computes scores.",
    STREAMS["regimes"]: "No numeric regime rule is approved. No pass assigns regime labels.",
    STREAMS["correlations"]: "btas.correlation_min_observations is not set. No pass computes correlations.",
    STREAMS["liquidity"]: "Quote sizes are unresolved: quotes.sizes_tao and btas.quote_sizes_tao differ. No pass stores runtime quotes.",
}


def render_dashboard(
    session: Session,
    *,
    window: str,
    lifecycle_id: int | str | None,
    min_tao_reserve: str | None,
    sort: str,
) -> tuple[int, str]:
    if window not in {"5m", "15m", "1h", "4h", "24h", "7d", "30d"}:
        return 400, _document(_error_block(400, "invalid_argument", "Unknown window"))
    if sort not in {"rank", "score"}:
        return 400, _document(_error_block(400, "invalid_argument", "Unknown sort"))
    minimum = _reserve(min_tao_reserve)
    if isinstance(minimum, str):
        return 400, _document(_error_block(400, "invalid_argument", minimum))
    selected = _lifecycle(lifecycle_id)
    if isinstance(selected, str):
        return 400, _document(_error_block(400, "invalid_argument", selected))
    if session.scalars(select(CollectionCheckpoint.stream).where(CollectionCheckpoint.stream.like("analytics_%"))).first() is None:
        return 503, _document(_error_block(503, "not_ready", "No analytics checkpoint") + _passes(session))
    if selected is not None and session.get(SubnetLifecycle, selected) is None:
        return 404, _document(_error_block(404, "not_found", f"Lifecycle {selected} is not stored"))
    lifecycle_id = selected
    sections = [
        _overview(session, window),
        _rankings(session, sort, minimum),
        _candles(session, lifecycle_id, window),
        _volume(session, lifecycle_id, window),
        _flows(session, lifecycle_id, window),
        _whales(session),
        _liquidity(session, lifecycle_id),
        _correlations(session, window),
        _regimes(session),
        _anomalies(session, lifecycle_id),
        _scores(session, lifecycle_id),
    ]
    filters = f"""
    <form method="get" action="/dashboard">
      <label>Window <input name="window" value="{html.escape(window)}"></label>
      <label>Lifecycle {_picker(session, lifecycle_id)}</label>
      <label>Minimum TAO reserve <input name="min_tao_reserve" value="{html.escape(min_tao_reserve or '')}"></label>
      <button type="submit">Apply filters</button>
    </form>
    <nav>
      <a href="/dashboard?window={html.escape(window)}&sort=rank">Sort by rank</a>
      <a href="/dashboard?window={html.escape(window)}&sort=score">Sort by score</a>
    </nav>
    """
    return 200, _document(filters + _passes(session) + "".join(sections))


def _lifecycle(value: int | str | None) -> int | str | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    try:
        parsed = int(value)
    except ValueError:
        return "Lifecycle is not an integer"
    if parsed < 1:
        return "Lifecycle is not an integer"
    return parsed


def _picker(session: Session, selected: int | None) -> str:
    rows = session.scalars(
        select(SubnetLifecycle)
        .where(SubnetLifecycle.ended_block.is_(None))
        .order_by(SubnetLifecycle.netuid)
    ).all()
    names = {row.netuid: row.name for row in session.scalars(select(Subnet))}
    options = ['<option value="">All lifecycles</option>']
    for row in rows:
        label = f"netuid {row.netuid}"
        if names.get(row.netuid):
            label += f" {names[row.netuid]}"
        label += f" (lifecycle {row.id}, {row.market_kind})"
        chosen = " selected" if row.id == selected else ""
        options.append(f'<option value="{row.id}"{chosen}>{html.escape(label)}</option>')
    return '<select name="lifecycle_id">' + "".join(options) + "</select>"


def _passes(session: Session) -> str:
    """One row per pass: its checkpoint and its last recorded state."""
    ingestion = session.get(CollectionCheckpoint, INGESTION)
    notes = []
    if ingestion is None or ingestion.last_block is None:
        notes.append("<p>Data not yet collected: no live_blocks checkpoint.</p>")
    elif ingestion.spec_version is not None and ingestion.spec_version not in SUPPORTED_SPECS:
        notes.append(
            _error_block(409, "unsupported_runtime", f"Ingestion spec {ingestion.spec_version} is not in {sorted(SUPPORTED_SPECS)}")
        )
    rows = []
    for stream in PASS_STREAMS:
        checkpoint = session.get(CollectionCheckpoint, stream)
        state = latest_status(session, stream)
        rows.append(
            [
                stream,
                "none" if checkpoint is None else checkpoint.last_block,
                "not run" if state is None else state[0],
                "" if state is None or state[1] is None else state[1],
            ]
        )
    return _section(
        "Pass status",
        "".join(notes) + _table(["Dataset", "Checkpoint block", "Last pass", "Detail"], rows),
    )


def _overview(session: Session, window: str) -> str:
    gate = _gate(session, STREAMS["overview"])
    if gate is not None:
        return _section("Overview", gate)
    rows = session.scalars(
        select(MarketOverview).where(MarketOverview.window == window).order_by(MarketOverview.bucket_start.desc()).limit(20)
    ).all()
    if not rows:
        return _section("Overview", _empty(STREAMS["overview"]))
    body = "".join(
        "<tr>"
        f"<td>{_text(row.bucket_start)}</td>"
        f"<td>{row.as_of_block}</td>"
        f"<td>{_rao(row.liquidity_tao_rao)}</td>"
        f"<td>{'observed' if row.observed else 'withheld'}</td>"
        "</tr>"
        for row in rows
    )
    return _section(
        "Overview",
        "<p>Unit: TAO reserve in rao. Time: UTC bucket start.</p>"
        "<table><tr><th>UTC bucket</th><th>As-of block</th><th>Liquidity rao</th><th>State</th></tr>"
        f"{body}</table>",
    )


def _rankings(session: Session, sort: str, minimum: Decimal | None) -> str:
    gate = _gate(session, STREAMS["scores"])
    if gate is not None:
        return _section("Rankings", gate)
    order = OpportunityScore.rank if sort == "rank" else OpportunityScore.score.desc()
    rows = session.scalars(
        select(OpportunityScore).where(OpportunityScore.score.is_not(None)).order_by(order).limit(100)
    ).all()
    kept = []
    withheld = 0
    for row in rows:
        lifecycle = session.get(SubnetLifecycle, row.lifecycle_id)
        if lifecycle is None or lifecycle.market_kind != "alpha_amm":
            continue
        reserve = _latest_reserve(session, row.lifecycle_id)
        if minimum is not None and (reserve is None or reserve < minimum):
            withheld += 1
            continue
        kept.append((row, reserve))
    if not kept:
        return _section("Rankings", _empty(STREAMS["scores"]) + f"<p>Withheld by the reserve filter: {withheld}.</p>")
    body = "".join(
        "<tr>"
        f"<td>{row.rank}</td><td>{row.lifecycle_id}</td><td>{row.score}</td>"
        f"<td>{row.as_of_block}</td><td>{_rao(reserve)}</td><td>observed</td>"
        "</tr>"
        for row, reserve in kept
    )
    return _section(
        "Rankings",
        "<p>Root is excluded. Unit: score is 0–100. Reserve is rao.</p>"
        f"<p>Withheld by the reserve filter: {withheld}.</p>"
        "<table><tr><th>Rank</th><th>Lifecycle</th><th>Score</th><th>As-of block</th><th>Reserve rao</th><th>State</th></tr>"
        f"{body}</table>",
    )


def _candles(session: Session, lifecycle_id: int | None, window: str) -> str:
    if lifecycle_id is None:
        return _section("Candles", "<p>Select a lifecycle. Spot and execution stay separate.</p>")
    gate = _gate(session, STREAMS["candles"])
    if gate is not None:
        return _section("Candles", gate)
    spot = _candle_rows(session, lifecycle_id, window, "spot_state")
    traded = _candle_rows(session, lifecycle_id, window, "executed_trade")
    spot_table = _table(
        ["UTC bucket", "Open rao", "High rao", "Low rao", "Close rao"],
        [[_text(row.bucket_start), _rao(row.open_price_rao), _rao(row.high_price_rao), _rao(row.low_price_rao), _rao(row.close_price_rao)] for row in spot],
    )
    trade_table = _table(
        ["UTC bucket", "Buy rao", "Sell rao", "Trade count"],
        [[_text(row.bucket_start), _rao(row.buy_tao_rao), _rao(row.sell_tao_rao), _text(row.trade_count)] for row in traded],
    )
    return _section("Candles", f"<h3>Spot</h3>{spot_table or _empty(STREAMS['candles'])}<h3>Executed trades</h3>{trade_table or _empty(STREAMS['candles'])}")


def _volume(session: Session, lifecycle_id: int | None, window: str) -> str:
    if lifecycle_id is None:
        return _section("Executed volume", "<p>Select a lifecycle.</p>")
    gate = _gate(session, STREAMS["flows"])
    if gate is not None:
        return _section("Executed volume", gate)
    rows = _flow_rows(session, lifecycle_id, window)
    if not rows:
        return _section("Executed volume", _empty(STREAMS["flows"]))
    return _section(
        "Executed volume",
        "<p>Unit: rao from classified user buy and user sell.</p>"
        + _table(
            ["UTC bucket", "As-of from bucket", "User buy rao", "User sell rao", "State"],
            [[_text(row.bucket_start), "withheld" if row.user_buy_tao_rao is None else "observed", _rao(row.user_buy_tao_rao), _rao(row.user_sell_tao_rao), "observed"] for row in rows],
        ),
    )


def _flows(session: Session, lifecycle_id: int | None, window: str) -> str:
    gate = _gate(session, STREAMS["flows"])
    if gate is not None:
        return _section("Capital flow", gate)
    query = select(CapitalFlow).where(CapitalFlow.interval == window).order_by(CapitalFlow.bucket_start.desc()).limit(100)
    if lifecycle_id is not None:
        query = query.where(CapitalFlow.lifecycle_id == lifecycle_id)
    rows = session.scalars(query).all()
    if not rows:
        return _section("Capital flow", _empty(STREAMS["flows"]))
    return _section(
        "Capital flow",
        "<p>Unit: user net TAO in rao. A missing cell is withheld.</p>"
        + _table(
            ["Lifecycle", "UTC bucket", "User net rao", "State"],
            [[_text(row.lifecycle_id), _text(row.bucket_start), _rao(row.user_net_tao_rao), "withheld" if row.user_net_tao_rao is None else "observed"] for row in rows],
        ),
    )


def _whales(session: Session) -> str:
    gate = _gate(session, STREAMS["whales"])
    if gate is not None:
        return _section("Whales", gate)
    rows = session.scalars(select(WhaleEvent).order_by(WhaleEvent.block_number.desc()).limit(50)).all()
    if not rows:
        return _section("Whales", _empty(STREAMS["whales"]))
    return _section(
        "Whales",
        _table(
            ["Block", "UTC time", "Type", "Threshold", "Value", "TAO rao"],
            [[_text(row.block_number), _text(row.event_time), row.event_type, row.threshold_name, _text(row.threshold_value), _rao(row.tao_rao)] for row in rows],
        ),
    )


def _liquidity(session: Session, lifecycle_id: int | None) -> str:
    if lifecycle_id is None:
        return _section("Liquidity", "<p>Select a lifecycle.</p>")
    gate = _gate(session, STREAMS["liquidity"])
    if gate is not None:
        return _section("Liquidity", gate)
    rows = session.scalars(
        select(LiquidityEstimate).where(LiquidityEstimate.lifecycle_id == lifecycle_id).order_by(LiquidityEstimate.block_number.desc()).limit(50)
    ).all()
    if not rows:
        return _section("Liquidity", _empty(STREAMS["liquidity"]))
    return _section(
        "Liquidity",
        "<p>Impact uses the runtime quote. Unit: rao and ratio.</p>"
        + _table(
            ["Block", "UTC quoted", "Direction", "Size rao", "Impact", "State"],
            [[_text(row.block_number), _text(row.quoted_at), row.direction, _rao(row.size_rao), _text(row.price_impact), "withheld" if row.price_impact is None else "observed"] for row in rows],
        ),
    )


def _correlations(session: Session, window: str) -> str:
    gate = _gate(session, STREAMS["correlations"])
    if gate is not None:
        return _section("Correlations", gate)
    rows = session.scalars(
        select(SubnetCorrelation).where(SubnetCorrelation.window == window).order_by(SubnetCorrelation.as_of_block.desc()).limit(50)
    ).all()
    if not rows:
        return _section("Correlations", _empty(STREAMS["correlations"]))
    return _section(
        "Correlations",
        _table(
            ["As-of block", "Pair", "Method", "Coefficient", "State"],
            [[_text(row.as_of_block), f"{row.lifecycle_a},{row.lifecycle_b}", row.method, _text(row.coefficient), "withheld" if row.coefficient is None else "observed"] for row in rows],
        ),
    )


def _regimes(session: Session) -> str:
    gate = _gate(session, STREAMS["regimes"])
    if gate is not None:
        return _section("Regimes", gate)
    rows = session.scalars(select(MarketRegime).order_by(MarketRegime.as_of_block.desc()).limit(20)).all()
    if not rows:
        return _section("Regimes", _empty(STREAMS["regimes"]))
    return _section(
        "Regimes",
        _table(
            ["As-of block", "Scope", "Label", "Evidence"],
            [[_text(row.as_of_block), row.scope, row.label, _text(row.evidence)] for row in rows],
        ),
    )


def _anomalies(session: Session, lifecycle_id: int | None) -> str:
    gate = _gate(session, STREAMS["anomalies"])
    if gate is not None:
        return _section("Anomalies", f"<p>{RESEARCH_LABEL}</p>{gate}")
    query = select(MarketAnomaly).order_by(MarketAnomaly.bucket_start.desc()).limit(50)
    if lifecycle_id is not None:
        query = query.where(MarketAnomaly.lifecycle_id == lifecycle_id)
    rows = session.scalars(query).all()
    label = f"<p>{RESEARCH_LABEL}</p>"
    if not rows:
        return _section("Anomalies", label + _empty(STREAMS["anomalies"]))
    return _section(
        "Anomalies",
        label
        + _table(
            ["UTC bucket", "Lifecycle", "Method", "Observed", "State"],
            [[_text(row.bucket_start), _text(row.lifecycle_id), row.method, _text(row.observed_value), row.status] for row in rows],
        ),
    )


def _scores(session: Session, lifecycle_id: int | None) -> str:
    if lifecycle_id is None:
        return _section("Historical scores", "<p>Select a lifecycle.</p>")
    gate = _gate(session, STREAMS["scores"])
    if gate is not None:
        return _section("Historical scores", gate)
    rows = session.scalars(
        select(OpportunityScore).where(OpportunityScore.lifecycle_id == lifecycle_id).order_by(OpportunityScore.as_of_block.desc())
    ).all()
    if not rows:
        return _section("Historical scores", _empty(STREAMS["scores"]))
    return _section(
        "Historical scores",
        _table(
            ["As-of block", "Score", "Exclusion", "State"],
            [[_text(row.as_of_block), _text(row.score), _text(row.excluded_reason), "withheld" if row.score is None else "observed"] for row in rows],
        ),
    )


def _candle_rows(session: Session, lifecycle_id: int, window: str, basis: str) -> list[MarketCandle]:
    return session.scalars(
        select(MarketCandle)
        .where(MarketCandle.lifecycle_id == lifecycle_id, MarketCandle.interval == window, MarketCandle.candle_basis == basis)
        .order_by(MarketCandle.bucket_start.desc())
        .limit(20)
    ).all()


def _flow_rows(session: Session, lifecycle_id: int, window: str) -> list[CapitalFlow]:
    return session.scalars(
        select(CapitalFlow)
        .where(CapitalFlow.lifecycle_id == lifecycle_id, CapitalFlow.interval == window)
        .order_by(CapitalFlow.bucket_start.desc())
        .limit(20)
    ).all()


def _latest_reserve(session: Session, lifecycle_id: int) -> Decimal | None:
    row = session.scalars(
        select(SubnetAnalysisSnapshot)
        .where(SubnetAnalysisSnapshot.lifecycle_id == lifecycle_id)
        .order_by(SubnetAnalysisSnapshot.as_of_block.desc())
    ).first()
    if row is None:
        return None
    return row.tao_reserve_rao


def _gate(session: Session, stream: str) -> str | None:
    if session.get(CollectionCheckpoint, stream) is not None:
        return None
    if stream in PENDING_METHODS:
        return _error_block(409, "method_not_configured", PENDING_METHODS[stream])
    state = latest_status(session, stream)
    if state is not None and state[0] in FAILURE_STATES:
        return _error_block(409, state[0], f"{stream}: {state[1] or 'no detail'}")
    return _error_block(409, "coverage_gap", f"No checkpoint for {stream}. No analytics pass has stored this dataset.")


def _reserve(value: str | None) -> Decimal | str | None:
    if value is None or value == "":
        return None
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        return "Minimum TAO reserve is not a decimal"
    if parsed < 0:
        return "Minimum TAO reserve is not a decimal"
    return parsed * Decimal(1_000_000_000)


def _error_block(status: int, code: str, message: str) -> str:
    return (
        f'<pre data-status="{status}">'
        + html.escape('{"error":{"code":"%s","message":"%s","details":{}}}' % (code, message))
        + "</pre>"
    )


def _empty(stream: str) -> str:
    return f"<p>No rows for covered dataset {html.escape(stream)}.</p>"


def _section(title: str, body: str) -> str:
    return f"<section><h2>{html.escape(title)}</h2>{body}</section>"


def _table(headers: list[str], rows: list[list[object]]) -> str:
    if not rows:
        return ""
    head = "".join(f"<th>{html.escape(header)}</th>" for header in headers)
    body = "".join("<tr>" + "".join(f"<td>{_text(cell)}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def _document(body: str) -> str:
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"color-scheme\" content=\"light\"><title>BTAS</title>"
        "<style>body{background:#fff;color:#111;font-family:sans-serif;margin:1.5rem}</style></head>"
        "<body><h1>BTAS research</h1>"
        + body
        + "</body></html>"
    )


def _text(value: object) -> str:
    if value is None:
        return "withheld"
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return html.escape(value.astimezone(timezone.utc).isoformat())
    return html.escape(str(value))


def _rao(value: Decimal | None) -> str:
    if value is None:
        return "withheld"
    return html.escape(str(value))
