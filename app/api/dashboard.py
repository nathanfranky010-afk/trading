"""Server-rendered research pages. Filters are GET. No transaction control is rendered."""

from __future__ import annotations

import html
import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import INGESTION, STATUSES as FAILURE_STATES, latest_status
from app.api.data_source import source_line
from app.api.live_view import live_section
from app.api.layout import (
    RESEARCH_LABEL,
    badge,
    candle_svg,
    decimal,
    number,
    page,
    section,
    series_svg,
    short,
    state_block,
    table,
    tao,
    text,
    volume_svg,
    when,
    withheld,
)
from app.auth.service import CURRENT
from app.blockchain.acceptance import decoder_accepted
from app.processing.anomalies import close_window_stats
from app.database.models import (
    Block,
    CapitalFlow,
    CollectionCheckpoint,
    DataQualityIssue,
    LiquidityEstimate,
    MarketAnomaly,
    MarketCandle,
    MarketOverview,
    MarketRegime,
    OpportunityScore,
    ScoreComponent,
    Subnet,
    SubnetAnalysisSnapshot,
    SubnetCorrelation,
    SubnetLifecycle,
    SubnetPoolSnapshot,
    SystemHealth,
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
    "analytics_regimes": "Regimes",
    "analytics_correlations": "Correlations",
    "analytics_scores": "Scores",
}
WINDOWS = ("5m", "15m", "1h", "4h", "24h", "7d", "30d")
REFRESH_SECONDS = {"0": 0, "30": 30, "60": 60, "300": 300}
SORTS = {"rank": "Rank", "score": "Score"}

PENDING_METHODS = {
    STREAMS["scores"]: "btas.scoring is not set in the configuration, so no pass computes scores.",
    STREAMS["regimes"]: "btas.regime is not set in the configuration, so no pass assigns regime labels.",
    STREAMS["correlations"]: "btas.correlation is not set in the configuration, so no pass computes correlations.",
    STREAMS["liquidity"]: "No runtime quote is stored for this dataset yet.",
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
    refresh: str | None = None,
) -> tuple[int, str]:
    banner = source_line(session, kind="live")

    def _document(body: str, refresh: int = 0) -> str:
        return page("Analytics", banner + body, active="/dashboard", refresh=refresh or None)

    if window not in WINDOWS:
        return 400, _document(state_block(400, "invalid_argument", "Unknown window"))
    if sort not in SORTS:
        return 400, _document(state_block(400, "invalid_argument", "Unknown sort"))
    if refresh not in (None, "") and refresh not in REFRESH_SECONDS:
        return 400, _document(state_block(400, "invalid_argument", "Unknown refresh interval"))
    refresh_seconds = 0 if not refresh else REFRESH_SECONDS[refresh]
    minimum = _reserve(min_tao_reserve)
    if isinstance(minimum, str):
        return 400, _document(state_block(400, "invalid_argument", minimum))
    selected = _lifecycle(lifecycle_id)
    if isinstance(selected, str):
        return 400, _document(state_block(400, "invalid_argument", selected))
    if session.scalars(select(CollectionCheckpoint.stream).where(CollectionCheckpoint.stream.like("analytics_%"))).first() is None:
        return 503, _document(
            live_section(session) + state_block(503, "not_ready", "No analytics checkpoint") + _passes(session),
            REFRESH_SECONDS,
        )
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
            view.reserves(selected),
            view.whales(selected),
            view.anomalies(selected),
            view.liquidity(selected),
            view.score_history(selected),
        ]
    trace = ""
    if selected is not None:
        lifecycle = session.get(SubnetLifecycle, selected)
        if lifecycle is not None:
            trace = trace_links(selected, lifecycle.netuid)
    body = (
        live_section(session)
        + _filters(session, window, selected, min_tao_reserve, sort, refresh_seconds)
        + trace
        + _passes(session)
        + "".join(sections)
        + view.pending()
    )
    return 200, _document(body, refresh_seconds)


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
        state = latest_status(session, stream)
        if state is None and stream in PENDING_METHODS:
            if stream not in self.waiting:
                self.waiting.append(stream)
            return False, ""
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
        latest = self.session.scalars(select(func.max(OpportunityScore.as_of_block))).first()
        at_latest = select(OpportunityScore).where(OpportunityScore.as_of_block == latest)
        rows = self.session.scalars(at_latest.where(OpportunityScore.score.is_not(None)).order_by(order).limit(100)).all()
        reasons: dict[str, int] = {}
        for row in self.session.scalars(at_latest.where(OpportunityScore.score.is_(None))):
            key = (row.excluded_reason or "unknown").split(":")[0]
            reasons[key] = reasons.get(key, 0) + 1
        excluded = ", ".join(f"{html.escape(key)} {count}" for key, count in sorted(reasons.items(), key=lambda item: -item[1]))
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
        note = (
            f'<p class="note">As-of block {number(latest)}. Withheld by the reserve filter: {held}.'
            + (f" Excluded by the method: {excluded}." if excluded else "")
            + "</p>"
        )
        if not kept:
            return section("Rankings", _empty(STREAMS["scores"]) + note)
        return section(
            "Rankings",
            note
            + table(
                ["Rank", "Subnet", "Score", "Reserve (TAO)"],
                [[text(row.rank), self.subnet(row.lifecycle_id), decimal(row.score, 1, signed=False), tao(reserve)] for row, reserve in kept],
                numeric={0, 2, 3},
                scroll=True,
            ),
            "Research priority from 0 to 100, not a probability. Factor scores are percentile ranks among eligible subnets "
            "at the same block. Root is excluded.",
        )

    def spot(self, lifecycle_id: int) -> str:
        ready, blocked = self._gate("Spot price", STREAMS["candles"])
        if not ready:
            return blocked
        rows = _candle_rows(self.session, lifecycle_id, self.window, "spot_state")
        chart = candle_svg(
            [
                (row.open_price_rao, row.high_price_rao, row.low_price_rao, row.close_price_rao)
                for row in reversed(rows)
                if None not in (row.open_price_rao, row.high_price_rao, row.low_price_rao, row.close_price_rao)
            ]
        )
        body = table(
            ["UTC bucket", "Open", "High", "Low", "Close"],
            [
                [
                    when(row.bucket_start),
                    tao(row.open_price_rao, missing="unavailable"),
                    tao(row.high_price_rao, missing="unavailable"),
                    tao(row.low_price_rao, missing="unavailable"),
                    tao(row.close_price_rao, missing="unavailable"),
                ]
                for row in rows
            ],
            numeric={1, 2, 3, 4},
            scroll=True,
        )
        return section(
            "Spot price",
            chart + (body or _empty(STREAMS["candles"])),
            "TAO per alpha from stored pool state. Equal neighboring candles are an unchanged chain spot.",
        )

    def executed(self, lifecycle_id: int) -> str:
        ready, blocked = self._gate("Executed trades", STREAMS["candles"])
        if not ready:
            return blocked
        rows = _candle_rows(self.session, lifecycle_id, self.window, "executed_trade")
        ordered = list(reversed(rows))
        chart = volume_svg(
            [row.buy_tao_rao for row in ordered],
            [row.sell_tao_rao for row in ordered],
        )
        body = table(
            ["UTC bucket", "Buy (TAO)", "Sell (TAO)", "Trades"],
            [
                [
                    when(row.bucket_start),
                    tao(row.buy_tao_rao, missing="no trades"),
                    tao(row.sell_tao_rao, missing="no trades"),
                    '<span class="muted">no trades</span>' if row.trade_count is None else text(row.trade_count),
                ]
                for row in rows
            ],
            numeric={1, 2, 3},
            scroll=True,
        )
        return section(
            "Executed trades",
            chart + (body or _empty(STREAMS["candles"])),
            "Classified user buys and sells. An empty bucket is labeled no trades. " + _quality_note(self.session),
        )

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
            chart = series_svg([row.user_net_tao_rao for row in reversed(rows)])
            return section(
                "Capital flow",
                chart
                + table(
                    ["UTC bucket", *columns],
                    [
                        [
                            when(row.bucket_start),
                            tao(row.user_buy_tao_rao, missing="withheld"),
                            tao(row.user_sell_tao_rao, missing="withheld"),
                            tao(row.user_net_tao_rao, missing="withheld"),
                        ]
                        for row in rows
                    ],
                    numeric={1, 2, 3},
                    scroll=True,
                ),
                "User TAO in and out of this subnet. Zero is a scanned empty book. Withheld means the bucket was not fully scanned. "
                + _quality_note(session),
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
            scope = (
                "This subnet filter hides balance transfers, which have no subnet. "
                if lifecycle_id is not None
                else ""
            )
            return section(
                "Whales",
                _empty(STREAMS["whales"])
                + f'<p class="note">{scope}A buy or sell is stored at 1,000 TAO or 1% of that block’s TAO reserve. '
                "The 99th percentile applies after 30 prior trades on the subnet. Price impact applies when the stored impact is at least 0.02.</p>",
            )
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
        latest = self.session.scalars(
            select(func.max(SubnetCorrelation.as_of_block)).where(SubnetCorrelation.window == self.window)
        ).first()
        if latest is None:
            stored = sorted(set(self.session.scalars(select(SubnetCorrelation.window).distinct())))
            hint = f" Stored windows: {', '.join(stored)}." if stored else ""
            return section("Correlations", _empty(STREAMS["correlations"]) + f'<p class="note">Window {html.escape(self.window)} has no rows.{hint}</p>')
        rows = self.session.scalars(
            select(SubnetCorrelation).where(SubnetCorrelation.window == self.window, SubnetCorrelation.as_of_block == latest)
        ).all()
        pairs: dict[tuple[int, int], dict[str, SubnetCorrelation]] = {}
        for row in rows:
            pairs.setdefault((row.lifecycle_a, row.lifecycle_b), {})[row.method] = row
        published = [(key, methods) for key, methods in pairs.items() if any(row.coefficient is not None for row in methods.values())]
        published.sort(key=lambda item: -abs(_coefficient(item[1], "spearman") or _coefficient(item[1], "pearson") or 0))
        counts = [row.observations for row in rows if row.coefficient is not None and row.observations]
        band = f"{2 / math.sqrt(min(counts)):.2f}" if counts else None
        note = (
            f'<p class="note">As-of block {number(latest)}. {len(published)} of {len(pairs)} pairs passed the observation and activity minimums.'
            + (f" With these sample sizes, |coefficient| below about {band} cannot be told apart from zero, and about 5% of pairs "
               "cross that line by chance." if band else "")
            + "</p>"
        )
        if not published:
            return section("Correlations", note)
        return section(
            "Correlations",
            note
            + table(
                ["Pair", "Spearman", "Pearson", "Returns"],
                [
                    [
                        f"{self.subnet(a)} / {self.subnet(b)}",
                        decimal(_coefficient(methods, "spearman")),
                        decimal(_coefficient(methods, "pearson")),
                        number(next(iter(methods.values())).observations),
                    ]
                    for (a, b), methods in published[:25]
                ],
                numeric={1, 2, 3},
                scroll=True,
            ),
            "Strongest 25 pairs by Spearman, which resists single-bucket spikes. Returns of TAO-quoted spot prices.",
        )

    def regimes(self) -> str:
        ready, blocked = self._gate("Regimes", STREAMS["regimes"])
        if not ready:
            return blocked
        latest = self.session.scalars(select(func.max(MarketRegime.as_of_block))).first()
        rows = self.session.scalars(select(MarketRegime).where(MarketRegime.as_of_block == latest)).all()
        if not rows:
            return section("Regimes", _empty(STREAMS["regimes"]))
        overall = next((row for row in rows if row.scope == "global"), None)
        subnets = sorted((row for row in rows if row.scope == "subnet"), key=lambda row: -_regime_t(row))
        counts: dict[str, int] = {}
        for row in subnets:
            counts[row.label] = counts.get(row.label, 0) + 1
        headline = (
            '<div class="summary">'
            + (
                f'<div class="stat"><b>{badge(overall.label)}</b><span>Market (alpha vs TAO)</span></div>'
                if overall is not None
                else ""
            )
            + "".join(f'<div class="stat"><b>{count}</b><span>{html.escape(label)}</span></div>' for label, count in sorted(counts.items()))
            + "</div>"
        )
        return section(
            "Regimes",
            f'<p class="note">As-of block {number(latest)}.</p>'
            + headline
            + table(
                ["Subnet", "Label", "Trend t", "Volatility", "Reason"],
                [
                    [
                        self.subnet(row.lifecycle_id),
                        text(row.label),
                        decimal(_evidence_decimal(row, "t")),
                        text(row.volatility_label) if row.volatility_label else withheld(),
                        text((row.evidence or {}).get("reason")),
                    ]
                    for row in subnets
                ],
                numeric={2},
                scroll=True,
            ),
            "Bullish or bearish when |t| ≥ 2 (24h drift over its own noise); sideways when |t| < 1; high volatility when "
            "volatility is at least twice its 7-day baseline. A label describes the past window and does not predict the next one.",
        )

    def anomalies(self, lifecycle_id: int | None) -> str:
        label = f'<p class="note">{RESEARCH_LABEL}</p>'
        ready, blocked = self._gate("Anomalies", STREAMS["anomalies"])
        if not ready:
            return blocked
        query = select(MarketAnomaly).where(MarketAnomaly.status == "open").order_by(MarketAnomaly.bucket_start.desc()).limit(50)
        if lifecycle_id is not None:
            query = query.where(MarketAnomaly.lifecycle_id == lifecycle_id)
        rows = self.session.scalars(query).all()
        superseded = self.session.scalar(
            select(func.count()).select_from(MarketAnomaly).where(MarketAnomaly.status == "superseded")
        )
        label += f'<p class="note">Superseded by the standard-deviation floor: {int(superseded or 0):,}.</p>'
        if not rows:
            return section("Anomalies", label + _empty(STREAMS["anomalies"]))
        return section(
            "Anomalies",
            label
            + table(
                ["UTC bucket", "Subnet", "Method", "Return (bps)", "Baseline std", "Z-score", "State"],
                [
                    [
                        when(row.bucket_start),
                        self.subnet(row.lifecycle_id),
                        text(row.method),
                        _basis_points((row.evidence or {}).get("return")),
                        _std_cell(self.session, row.lifecycle_id, row.bucket_start),
                        decimal(row.observed_value),
                        text(row.status),
                    ]
                    for row in rows
                ],
                numeric={3, 4, 5},
                scroll=True,
            ),
            "A Z-score uses the prior 30 returns. Return is shown in basis points; the full ratio stays in the tooltip. "
            "A new pass stores no Z-score when that baseline standard deviation is below 0.00001.",
        )

    def reserves(self, lifecycle_id: int) -> str:
        rows = _reserve_rows(self.session, lifecycle_id)
        if not rows:
            return section("Reserves", '<p class="muted">No pool snapshots in the recent stored blocks.</p>')
        tao_line = series_svg([row.tao_reserve_rao for row in rows], color="var(--accent)")
        alpha_line = series_svg([row.alpha_reserve_rao for row in rows], color="var(--warn)")
        body = table(
            ["Block", "TAO reserve", "Alpha reserve", "Spot"],
            [
                [number(row.block_number), tao(row.tao_reserve_rao), tao(row.alpha_reserve_rao), tao(row.spot_price_rao, missing="unavailable")]
                for row in reversed(rows[-24:])
            ],
            numeric={0, 1, 2, 3},
            scroll=True,
        )
        return section(
            "Reserves",
            tao_line + alpha_line + body,
            "TAO reserve, then alpha reserve, from pool snapshots on recent stored blocks. A missing reserve stays unavailable.",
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
        newest = rows[0]
        parts = self.session.scalars(
            select(ScoreComponent).where(
                ScoreComponent.lifecycle_id == lifecycle_id,
                ScoreComponent.as_of_block == newest.as_of_block,
                ScoreComponent.score_version == newest.score_version,
            )
        ).all()
        components = (
            table(
                ["Factor", "Weight %", "Factor score", "Contribution", "Raw value"],
                [
                    [
                        text(part.factor.replace("_", " ")),
                        number(part.weight_pct),
                        decimal(part.factor_score, 1, signed=False),
                        decimal(part.contribution, 2, signed=False),
                        text((part.evidence or {}).get("raw") or (part.evidence or {}).get("label")),
                    ]
                    for part in parts
                ],
                numeric={1, 2, 3},
            )
            if parts
            else ""
        )
        return section(
            "Score history",
            (f'<p class="note">Components at block {number(newest.as_of_block)}.</p>' + components if components else "")
            + table(
                ["As-of block", "Score", "Rank", "Exclusion"],
                [[number(row.as_of_block), decimal(row.score, 1, signed=False), text(row.rank), text(row.excluded_reason)] for row in rows],
                numeric={0, 1, 2},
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


def trace_links(lifecycle_id: int, netuid: int) -> str:
    """Links that keep this subnet. Risk and paper are not filtered by lifecycle."""
    return (
        '<p class="chips" aria-label="Subnet trace">'
        f'<a href="/btss?lifecycle_id={lifecycle_id}">Signals for this lifecycle</a>'
        f'<a href="/btbs?netuid={netuid}">Simulations for netuid {netuid}</a>'
        '<a href="/btrs">Risk decisions</a>'
        '<a href="/btps">Paper</a>'
        "</p>"
        "<p class=\"note\">Signals keep this lifecycle. Simulations filter this netuid. "
        "Risk and paper are separate records; open a decision or account there.</p>"
    )


def _filters(session: Session, window: str, selected: int | None, minimum: str | None, sort: str, refresh: int) -> str:
    windows = "".join(
        f'<option value="{value}"{" selected" if value == window else ""}>{value}</option>' for value in WINDOWS
    )
    sorts = "".join(
        f'<option value="{value}"{" selected" if value == sort else ""}>{label}</option>' for value, label in SORTS.items()
    )
    refreshes = "".join(
        f'<option value="{value}"{" selected" if int(value) == refresh else ""}>{label}</option>'
        for value, label in (("0", "Off"), ("30", "30s"), ("60", "60s"), ("300", "5m"))
    )
    return (
        '<form class="filters" method="get" action="/dashboard">'
        f'<label>Subnet {_picker(session, selected)}</label>'
        f'<label>Window <select name="window">{windows}</select></label>'
        f'<label>Minimum reserve (TAO) <input name="min_tao_reserve" inputmode="decimal" size="10" '
        f'placeholder="any" value="{html.escape(minimum or "")}"></label>'
        f'<label>Rank by <select name="sort">{sorts}</select></label>'
        f'<label>Refresh <select name="refresh">{refreshes}</select></label>'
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
    elif ingestion.spec_version is not None and not decoder_accepted(session, ingestion.spec_version):
        notes.append(
            state_block(409, "unsupported_runtime", f"Ingestion spec {ingestion.spec_version} has no accepted decoder.")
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
    compatible = "—"
    if ingestion is not None and ingestion.spec_version is not None:
        compatible = "accepted" if decoder_accepted(session, ingestion.spec_version) else "refused"
    freshness = _freshness(session, ingestion)
    health = _health(session)
    summary = (
        '<div class="summary">'
        f'<div class="stat"><b>{block}</b><span>Latest collected block</span></div>'
        f'<div class="stat"><b>{spec}</b><span>Runtime spec</span></div>'
        f'<div class="stat"><b>{html.escape(compatible)}</b><span>Runtime compatibility</span></div>'
        f'<div class="stat"><b>{freshness}</b><span>Data freshness</span></div>'
        f'<div class="stat"><b>{health}</b><span>Latest health sample</span></div>'
        f'<div class="stat"><b>{current} / {len(PASS_STREAMS)}</b><span>Passes current</span></div>'
        "</div>"
    )
    principal = CURRENT.get()
    if principal is not None and principal.is_admin:
        details = (
            f'<details{" open" if attention else ""}><summary>Pass status</summary>'
            + table(["Dataset", "Checkpoint block", "Last pass", "Detail"], rows, numeric={1})
            + "</details>"
        )
    else:
        details = '<p class="note">Per-pass detail is shown to admins.</p>'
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


def _coefficient(methods: dict[str, SubnetCorrelation], method: str) -> Decimal | None:
    row = methods.get(method)
    return None if row is None else row.coefficient


def _evidence_decimal(row: MarketRegime, key: str) -> Decimal | None:
    value = (row.evidence or {}).get(key)
    try:
        return None if value is None else Decimal(str(value))
    except InvalidOperation:
        return None


def _regime_t(row: MarketRegime) -> Decimal:
    value = _evidence_decimal(row, "t")
    return Decimal("-1e9") if value is None else value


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


def _basis_points(raw: object) -> str:
    if raw is None:
        return withheld()
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return withheld()
    shown = value * Decimal(10000)
    return f'<span title="{html.escape(str(value))}">{shown:,.2f} bps</span>'


def _std_cell(session: Session, lifecycle_id: int, bucket_start) -> str:
    rows = list(
        reversed(
            session.scalars(
                select(MarketCandle)
                .where(
                    MarketCandle.lifecycle_id == lifecycle_id,
                    MarketCandle.candle_basis == "spot_state",
                    MarketCandle.interval == "5m",
                    MarketCandle.bucket_start <= bucket_start,
                    MarketCandle.close_price_rao.is_not(None),
                )
                .order_by(MarketCandle.bucket_start.desc())
                .limit(32)
            ).all()
        )
    )
    width = timedelta(minutes=5)
    adjacent = len(rows) == 32 and rows[-1].bucket_start == bucket_start and all(
        after.bucket_start - before.bucket_start == width for before, after in zip(rows, rows[1:])
    )
    stats = close_window_stats([int(row.close_price_rao) for row in rows]) if adjacent else None
    if stats is None:
        return withheld()
    return f'<span title="{html.escape(str(stats[1]))}">{stats[1]:.8f}</span>'


def _quality_note(session: Session) -> str:
    counts = dict(
        session.execute(
            select(DataQualityIssue.issue_code, func.count())
            .where(DataQualityIssue.issue_code.in_(("fee_identity", "missing_price")))
            .group_by(DataQualityIssue.issue_code)
        ).all()
    )
    fee = int(counts.get("fee_identity", 0))
    missing = int(counts.get("missing_price", 0))
    return f"Fee-identity quarantines: {fee:,}. Missing-price windows: {missing:,}."


def _reserve_rows(session: Session, lifecycle_id: int) -> list[SubnetPoolSnapshot]:
    ingestion = session.get(CollectionCheckpoint, INGESTION)
    if ingestion is None or ingestion.last_block is None:
        return []
    start = max(ingestion.last_block - 240, 0)
    return list(
        session.scalars(
            select(SubnetPoolSnapshot)
            .where(
                SubnetPoolSnapshot.lifecycle_id == lifecycle_id,
                SubnetPoolSnapshot.block_number.between(start, ingestion.last_block),
            )
            .order_by(SubnetPoolSnapshot.block_number)
        )
    )


def _freshness(session: Session, ingestion: CollectionCheckpoint | None) -> str:
    if ingestion is None or ingestion.last_block is None:
        return "unavailable"
    block = session.get(Block, ingestion.last_block)
    if block is None or block.block_time is None:
        return "unavailable"
    moment = block.block_time if block.block_time.tzinfo else block.block_time.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - moment
    label = "current" if age <= timedelta(minutes=15) else "stale"
    return f'<span title="{html.escape(moment.isoformat())}">{label}</span>'


def _health(session: Session) -> str:
    row = session.scalars(select(SystemHealth).order_by(SystemHealth.sampled_at.desc()).limit(1)).first()
    if row is None:
        return "unavailable"
    finalized = "—" if row.finalized_height is None else number(row.finalized_height)
    processed = "—" if row.committed_height is None else number(row.committed_height)
    return (
        f'<span title="{html.escape(row.process)} sampled {row.sampled_at.isoformat()}">'
        f"finalized {finalized} · processed {processed}</span>"
    )


def _document(body: str, refresh: int = 0) -> str:
    return page("Analytics", body, active="/dashboard", refresh=refresh or None)
