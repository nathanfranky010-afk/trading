"""Server-rendered research pages. Filters are GET. No transaction control is rendered."""

from __future__ import annotations

import html
from datetime import timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import INGESTION, STATUSES as FAILURE_STATES, latest_status
from app.api.layout import (
    RESEARCH_LABEL,
    badge,
    number,
    page,
    section,
    short,
    state_block,
    table,
    tao,
    text,
    when,
)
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
PASS_STREAMS = {
    "analytics_market_overviews": "Market overview",
    "analytics_subnet_analysis": "Subnet analysis",
    "analytics_trades": "Trades",
    "analytics_candles": "Candles",
    "analytics_flows": "Capital flow",
    "analytics_whales": "Whales",
    "analytics_anomalies": "Anomalies",
}
WINDOWS = ("5m", "15m", "1h", "4h", "24h", "7d", "30d")
SORTS = {"rank": "Rank", "score": "Score"}

PENDING_METHODS = {
    STREAMS["scores"]: "No approved method turns raw measurements into 0–100 factor scores. No pass computes scores.",
    STREAMS["regimes"]: "No numeric regime rule is approved. No pass assigns regime labels.",
    STREAMS["correlations"]: "btas.correlation_min_observations is not set. No pass computes correlations.",
    STREAMS["liquidity"]: "Quote sizes are unresolved: quotes.sizes_tao and btas.quote_sizes_tao differ. No pass stores runtime quotes.",
}
PENDING_TITLES = {
    STREAMS["scores"]: "Rankings and score history",
    STREAMS["regimes"]: "Regimes",
    STREAMS["correlations"]: "Correlations",
    STREAMS["liquidity"]: "Liquidity",
}
DONE = {"processed", "up_to_date"}


def render_dashboard(
    session: Session,
    *,
    window: str,
    lifecycle_id: int | str | None,
    min_tao_reserve: str | None,
    sort: str,
) -> tuple[int, str]:
    if window not in WINDOWS:
        return 400, _document(state_block(400, "invalid_argument", "Unknown window"))
    if sort not in SORTS:
        return 400, _document(state_block(400, "invalid_argument", "Unknown sort"))
    minimum = _reserve(min_tao_reserve)
    if isinstance(minimum, str):
        return 400, _document(state_block(400, "invalid_argument", minimum))
    selected = _lifecycle(lifecycle_id)
    if isinstance(selected, str):
        return 400, _document(state_block(400, "invalid_argument", selected))
    if session.scalars(select(CollectionCheckpoint.stream).where(CollectionCheckpoint.stream.like("analytics_%"))).first() is None:
        return 503, _document(state_block(503, "not_ready", "No analytics checkpoint") + _passes(session))
    if selected is not None and session.get(SubnetLifecycle, selected) is None:
        return 404, _document(state_block(404, "not_found", f"Lifecycle {selected} is not stored"))
    names = _names(session)
    view = _View(session, names, window)
    if selected is None:
        sections = [
            view.overview(),
            view.flows(None),
            view.whales(None),
            view.anomalies(None),
            view.rankings(sort, minimum),
            view.correlations(),
            view.regimes(),
            section(
                "Subnet detail",
                "<p>Select a lifecycle. Candles, executed trades, liquidity and score history are per subnet.</p>",
            ),
        ]
    else:
        sections = [
            _subnet_card(session, selected, names),
            '<div class="grid">' + view.spot(selected) + view.executed(selected) + "</div>",
            view.flows(selected),
            view.whales(selected),
            view.anomalies(selected),
            view.liquidity(selected),
            view.score_history(selected),
        ]
    body = _filters(session, window, selected, min_tao_reserve, sort) + _passes(session) + "".join(sections) + view.pending()
    return 200, _document(body)


class _View:
    """Section builders. Sections whose method is not configured are collected into one box."""

    def __init__(self, session: Session, names: dict[int, str], window: str) -> None:
        self.session = session
        self.names = names
        self.window = window
        self.waiting: list[str] = []

    def _gate(self, title: str, stream: str) -> tuple[bool, str]:
        session = self.session
        if session.get(CollectionCheckpoint, stream) is not None:
            return True, ""
        if stream in PENDING_METHODS:
            if stream not in self.waiting:
                self.waiting.append(stream)
            return False, ""
        state = latest_status(session, stream)
        if state is not None and state[0] in FAILURE_STATES:
            return False, section(title, state_block(409, state[0], f"{stream}: {state[1] or 'no detail'}"))
        return False, section(
            title, state_block(409, "coverage_gap", f"No checkpoint for {stream}. No analytics pass has stored this dataset.")
        )

    def subnet(self, lifecycle_id: int) -> str:
        return html.escape(self.names.get(lifecycle_id, f"lifecycle {lifecycle_id}"))

    def overview(self) -> str:
        ready, blocked = self._gate("Market overview", STREAMS["overview"])
        if not ready:
            return blocked
        rows = self.session.scalars(
            select(MarketOverview).where(MarketOverview.window == self.window).order_by(MarketOverview.bucket_start.desc()).limit(12)
        ).all()
        if not rows:
            return section("Market overview", _empty(STREAMS["overview"]))
        return section(
            "Market overview",
            table(
                ["UTC bucket", "As-of block", "Liquidity (TAO)", "State"],
                [[when(row.bucket_start), number(row.as_of_block), tao(row.liquidity_tao_rao), "observed" if row.observed else "withheld"] for row in rows],
                numeric={1, 2},
            ),
            "Total TAO reserve across subnets, by bucket.",
        )

    def rankings(self, sort: str, minimum: Decimal | None) -> str:
        ready, blocked = self._gate("Rankings", STREAMS["scores"])
        if not ready:
            return blocked
        order = OpportunityScore.rank if sort == "rank" else OpportunityScore.score.desc()
        rows = self.session.scalars(
            select(OpportunityScore).where(OpportunityScore.score.is_not(None)).order_by(order).limit(100)
        ).all()
        kept = []
        held = 0
        for row in rows:
            lifecycle = self.session.get(SubnetLifecycle, row.lifecycle_id)
            if lifecycle is None or lifecycle.market_kind != "alpha_amm":
                continue
            reserve = _latest_reserve(self.session, row.lifecycle_id)
            if minimum is not None and (reserve is None or reserve < minimum):
                held += 1
                continue
            kept.append((row, reserve))
        note = f"<p class=\"note\">Withheld by the reserve filter: {held}.</p>"
        if not kept:
            return section("Rankings", _empty(STREAMS["scores"]) + note)
        return section(
            "Rankings",
            note
            + table(
                ["Rank", "Subnet", "Score", "As-of block", "Reserve (TAO)"],
                [[text(row.rank), self.subnet(row.lifecycle_id), text(row.score), number(row.as_of_block), tao(reserve)] for row, reserve in kept],
                numeric={0, 2, 3, 4},
                scroll=True,
            ),
            "Root is excluded. Score is 0–100.",
        )

    def spot(self, lifecycle_id: int) -> str:
        ready, blocked = self._gate("Spot price", STREAMS["candles"])
        if not ready:
            return blocked
        rows = _candle_rows(self.session, lifecycle_id, self.window, "spot_state")
        body = table(
            ["UTC bucket", "Open", "High", "Low", "Close"],
            [[when(row.bucket_start), tao(row.open_price_rao), tao(row.high_price_rao), tao(row.low_price_rao), tao(row.close_price_rao)] for row in rows],
            numeric={1, 2, 3, 4},
            scroll=True,
        )
        return section("Spot price", body or _empty(STREAMS["candles"]), "TAO per alpha from stored pool state.")

    def executed(self, lifecycle_id: int) -> str:
        ready, blocked = self._gate("Executed trades", STREAMS["candles"])
        if not ready:
            return blocked
        rows = _candle_rows(self.session, lifecycle_id, self.window, "executed_trade")
        body = table(
            ["UTC bucket", "Buy (TAO)", "Sell (TAO)", "Trades"],
            [[when(row.bucket_start), tao(row.buy_tao_rao), tao(row.sell_tao_rao), text(row.trade_count)] for row in rows],
            numeric={1, 2, 3},
            scroll=True,
        )
        return section("Executed trades", body or _empty(STREAMS["candles"]), "Classified user buys and sells.")

    def flows(self, lifecycle_id: int | None) -> str:
        ready, blocked = self._gate("Capital flow", STREAMS["flows"])
        if not ready:
            return blocked
        session = self.session
        columns = ["Buy (TAO)", "Sell (TAO)", "Net (TAO)"]
        if lifecycle_id is not None:
            rows = _flow_rows(session, lifecycle_id, self.window)
            if not rows:
                return section("Capital flow", _empty(STREAMS["flows"]))
            return section(
                "Capital flow",
                table(
                    ["UTC bucket", *columns],
                    [[when(row.bucket_start), tao(row.user_buy_tao_rao), tao(row.user_sell_tao_rao), tao(row.user_net_tao_rao)] for row in rows],
                    numeric={1, 2, 3},
                    scroll=True,
                ),
                "User TAO in and out of this subnet. A withheld bucket had a quarantined event or partial coverage.",
            )
        latest = session.scalars(select(func.max(CapitalFlow.bucket_start)).where(CapitalFlow.interval == self.window)).one()
        if latest is None:
            return section("Capital flow", _empty(STREAMS["flows"]))
        bucket = select(CapitalFlow).where(CapitalFlow.interval == self.window, CapitalFlow.bucket_start == latest)
        rows = session.scalars(
            bucket.where(CapitalFlow.user_net_tao_rao != 0).order_by(func.abs(CapitalFlow.user_net_tao_rao).desc()).limit(15)
        ).all()
        held = len(session.scalars(bucket.where(CapitalFlow.user_net_tao_rao.is_(None))).all())
        quiet = len(session.scalars(bucket.where(CapitalFlow.user_net_tao_rao == 0)).all())
        return section(
            "Capital flow",
            table(
                ["Subnet", *columns],
                [[self.subnet(row.lifecycle_id), tao(row.user_buy_tao_rao), tao(row.user_sell_tao_rao), tao(row.user_net_tao_rao)] for row in rows],
                numeric={1, 2, 3},
            )
            or _empty(STREAMS["flows"]),
            f"Largest net user moves in the latest closed {self.window} bucket, {latest.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC. "
            f"Subnets with zero net: {quiet}. Withheld: {held}.",
        )

    def whales(self, lifecycle_id: int | None) -> str:
        ready, blocked = self._gate("Whales", STREAMS["whales"])
        if not ready:
            return blocked
        query = select(WhaleEvent).order_by(WhaleEvent.block_number.desc()).limit(50)
        if lifecycle_id is not None:
            query = query.where(WhaleEvent.lifecycle_id == lifecycle_id)
        rows = self.session.scalars(query).all()
        if not rows:
            return section("Whales", _empty(STREAMS["whales"]))
        return section(
            "Whales",
            table(
                ["UTC time", "Subnet", "Type", "Wallet", "Value (TAO)", "Threshold"],
                [
                    [
                        when(row.event_time),
                        '<span class="muted" title="Balance transfers have no subnet">—</span>'
                        if row.lifecycle_id is None
                        else self.subnet(row.lifecycle_id),
                        badge(row.event_type.replace("_", " "), "warn" if row.severity == "high" else ""),
                        short(row.wallet),
                        tao(row.value_tao_rao),
                        f"{html.escape(row.threshold_name)} ≥ {text(row.threshold_value)}",
                    ]
                    for row in rows
                ],
                numeric={4},
                scroll=True,
            ),
        )

    def liquidity(self, lifecycle_id: int) -> str:
        ready, blocked = self._gate("Liquidity", STREAMS["liquidity"])
        if not ready:
            return blocked
        rows = self.session.scalars(
            select(LiquidityEstimate).where(LiquidityEstimate.lifecycle_id == lifecycle_id).order_by(LiquidityEstimate.block_number.desc()).limit(50)
        ).all()
        if not rows:
            return section("Liquidity", _empty(STREAMS["liquidity"]))
        return section(
            "Liquidity",
            table(
                ["Block", "UTC quoted", "Direction", "Size (TAO)", "Impact"],
                [[number(row.block_number), when(row.quoted_at), text(row.direction), tao(row.size_rao), text(row.price_impact)] for row in rows],
                numeric={0, 3, 4},
                scroll=True,
            ),
            "Impact uses the runtime quote.",
        )

    def correlations(self) -> str:
        ready, blocked = self._gate("Correlations", STREAMS["correlations"])
        if not ready:
            return blocked
        rows = self.session.scalars(
            select(SubnetCorrelation).where(SubnetCorrelation.window == self.window).order_by(SubnetCorrelation.as_of_block.desc()).limit(50)
        ).all()
        if not rows:
            return section("Correlations", _empty(STREAMS["correlations"]))
        return section(
            "Correlations",
            table(
                ["As-of block", "Pair", "Method", "Coefficient"],
                [[number(row.as_of_block), f"{self.subnet(row.lifecycle_a)} / {self.subnet(row.lifecycle_b)}", text(row.method), text(row.coefficient)] for row in rows],
                numeric={0, 3},
                scroll=True,
            ),
        )

    def regimes(self) -> str:
        ready, blocked = self._gate("Regimes", STREAMS["regimes"])
        if not ready:
            return blocked
        rows = self.session.scalars(select(MarketRegime).order_by(MarketRegime.as_of_block.desc()).limit(20)).all()
        if not rows:
            return section("Regimes", _empty(STREAMS["regimes"]))
        return section(
            "Regimes",
            table(
                ["As-of block", "Scope", "Label", "Evidence"],
                [[number(row.as_of_block), text(row.scope), text(row.label), text(row.evidence)] for row in rows],
                numeric={0},
            ),
        )

    def anomalies(self, lifecycle_id: int | None) -> str:
        label = f'<p class="note">{RESEARCH_LABEL}</p>'
        ready, blocked = self._gate("Anomalies", STREAMS["anomalies"])
        if not ready:
            return blocked
        query = select(MarketAnomaly).order_by(MarketAnomaly.bucket_start.desc()).limit(50)
        if lifecycle_id is not None:
            query = query.where(MarketAnomaly.lifecycle_id == lifecycle_id)
        rows = self.session.scalars(query).all()
        if not rows:
            return section("Anomalies", label + _empty(STREAMS["anomalies"]))
        return section(
            "Anomalies",
            label
            + table(
                ["UTC bucket", "Subnet", "Method", "Observed", "State"],
                [[when(row.bucket_start), self.subnet(row.lifecycle_id), text(row.method), text(row.observed_value), text(row.status)] for row in rows],
                numeric={3},
                scroll=True,
            ),
        )

    def score_history(self, lifecycle_id: int) -> str:
        ready, blocked = self._gate("Score history", STREAMS["scores"])
        if not ready:
            return blocked
        rows = self.session.scalars(
            select(OpportunityScore).where(OpportunityScore.lifecycle_id == lifecycle_id).order_by(OpportunityScore.as_of_block.desc())
        ).all()
        if not rows:
            return section("Score history", _empty(STREAMS["scores"]))
        return section(
            "Score history",
            table(
                ["As-of block", "Score", "Exclusion"],
                [[number(row.as_of_block), text(row.score), text(row.excluded_reason)] for row in rows],
                numeric={0, 1},
                scroll=True,
            ),
        )

    def pending(self) -> str:
        if not self.waiting:
            return ""
        items = "".join(
            f"<li><b>{html.escape(PENDING_TITLES[stream])}</b> "
            f'<span data-status="409">{badge("method_not_configured")}</span>'
            f'<div class="note">{html.escape(PENDING_METHODS[stream])}</div></li>'
            for stream in self.waiting
        )
        return section(
            "Waiting on approved methods",
            f'<ul class="plain">{items}</ul>',
            "These sections stay empty until their method is approved in the docs.",
        )


def _filters(session: Session, window: str, selected: int | None, minimum: str | None, sort: str) -> str:
    windows = "".join(
        f'<option value="{value}"{" selected" if value == window else ""}>{value}</option>' for value in WINDOWS
    )
    sorts = "".join(
        f'<option value="{value}"{" selected" if value == sort else ""}>{label}</option>' for value, label in SORTS.items()
    )
    return (
        '<form class="filters" method="get" action="/dashboard">'
        f'<label>Subnet {_picker(session, selected)}</label>'
        f'<label>Window <select name="window">{windows}</select></label>'
        f'<label>Minimum reserve (TAO) <input name="min_tao_reserve" inputmode="decimal" size="10" '
        f'placeholder="any" value="{html.escape(minimum or "")}"></label>'
        f'<label>Rank by <select name="sort">{sorts}</select></label>'
        '<button type="submit">Apply</button>'
        "</form>"
    )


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


def _names(session: Session) -> dict[int, str]:
    subnets = {row.netuid: row.name for row in session.scalars(select(Subnet))}
    names = {}
    for row in session.scalars(select(SubnetLifecycle)):
        label = f"netuid {row.netuid}"
        if row.market_kind == "root":
            label += " · root"
        elif subnets.get(row.netuid):
            label += f" · {subnets[row.netuid]}"
        names[row.id] = label
    return names


def _picker(session: Session, selected: int | None) -> str:
    rows = session.scalars(
        select(SubnetLifecycle).where(SubnetLifecycle.ended_block.is_(None)).order_by(SubnetLifecycle.netuid)
    ).all()
    names = _names(session)
    options = ['<option value="">All subnets</option>']
    for row in rows:
        chosen = " selected" if row.id == selected else ""
        options.append(
            f'<option value="{row.id}"{chosen}>{html.escape(names[row.id])}</option>'
        )
    return '<select name="lifecycle_id">' + "".join(options) + "</select>"


def _passes(session: Session) -> str:
    """Headline numbers, then one row per pass with its checkpoint and last recorded state."""
    ingestion = session.get(CollectionCheckpoint, INGESTION)
    notes = []
    attention = False
    if ingestion is None or ingestion.last_block is None:
        notes.append(state_block(503, "not_ready", "Data not yet collected: no live_blocks checkpoint."))
        attention = True
    elif ingestion.spec_version is not None and ingestion.spec_version not in SUPPORTED_SPECS:
        notes.append(
            state_block(409, "unsupported_runtime", f"Ingestion spec {ingestion.spec_version} is not in {sorted(SUPPORTED_SPECS)}")
        )
        attention = True
    rows = []
    current = 0
    for stream, title in PASS_STREAMS.items():
        checkpoint = session.get(CollectionCheckpoint, stream)
        state = latest_status(session, stream)
        code = None if state is None else state[0]
        if code is None and checkpoint is not None:
            code = "stored"
        if code in DONE or code == "stored":
            current += 1
        if code in {"processing_failed", "unsupported_runtime"}:
            attention = True
        tone = "ok" if code in DONE or code == "stored" else "bad" if code in {"processing_failed", "unsupported_runtime"} else "warn" if code else ""
        rows.append(
            [
                f"{html.escape(title)}<div class=\"note\">{html.escape(stream)}</div>",
                "none" if checkpoint is None else number(checkpoint.last_block),
                badge(code or "not run", tone),
                "" if state is None or state[1] is None else html.escape(state[1]),
            ]
        )
    block = "—" if ingestion is None or ingestion.last_block is None else number(ingestion.last_block)
    spec = "—" if ingestion is None or ingestion.spec_version is None else html.escape(str(ingestion.spec_version))
    summary = (
        '<div class="summary">'
        f'<div class="stat"><b>{block}</b><span>Latest collected block</span></div>'
        f'<div class="stat"><b>{spec}</b><span>Runtime spec</span></div>'
        f'<div class="stat"><b>{current} / {len(PASS_STREAMS)}</b><span>Passes current</span></div>'
        "</div>"
    )
    details = (
        f'<details{" open" if attention else ""}><summary>Pass status</summary>'
        + table(["Dataset", "Checkpoint block", "Last pass", "Detail"], rows, numeric={1})
        + "</details>"
    )
    return f"<section>{summary}{''.join(notes)}{details}</section>"


def _subnet_card(session: Session, lifecycle_id: int, names: dict[int, str]) -> str:
    lifecycle = session.get(SubnetLifecycle, lifecycle_id)
    latest = session.scalars(
        select(SubnetAnalysisSnapshot)
        .where(SubnetAnalysisSnapshot.lifecycle_id == lifecycle_id)
        .order_by(SubnetAnalysisSnapshot.as_of_block.desc())
    ).first()
    stats = [
        (html.escape(lifecycle.market_kind), "Market kind"),
        (number(lifecycle.registered_at_block), "Registered at block"),
    ]
    if latest is not None:
        stats += [
            (tao(latest.spot_price_rao), "Spot (TAO per alpha)"),
            (tao(latest.tao_reserve_rao), "TAO reserve"),
            (tao(latest.alpha_reserve_rao), "Alpha reserve"),
            (number(latest.as_of_block), "As-of block"),
        ]
    cells = "".join(f'<div class="stat"><b>{value}</b><span>{label}</span></div>' for value, label in stats)
    return section(names.get(lifecycle_id, f"lifecycle {lifecycle_id}"), f'<div class="summary">{cells}</div>')


def _candle_rows(session: Session, lifecycle_id: int, window: str, basis: str) -> list[MarketCandle]:
    return session.scalars(
        select(MarketCandle)
        .where(MarketCandle.lifecycle_id == lifecycle_id, MarketCandle.interval == window, MarketCandle.candle_basis == basis)
        .order_by(MarketCandle.bucket_start.desc())
        .limit(24)
    ).all()


def _flow_rows(session: Session, lifecycle_id: int, window: str) -> list[CapitalFlow]:
    return session.scalars(
        select(CapitalFlow)
        .where(CapitalFlow.lifecycle_id == lifecycle_id, CapitalFlow.interval == window)
        .order_by(CapitalFlow.bucket_start.desc())
        .limit(24)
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


def _empty(stream: str) -> str:
    return f'<p class="muted">No matching records. No rows for covered dataset {html.escape(stream)}.</p>'


def _document(body: str) -> str:
    return page("Analytics", body, active="/dashboard")
