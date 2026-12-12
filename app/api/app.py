"""Read-only BTAS routes on the existing error document. No chain calls."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import Depends, FastAPI, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.api.btbs_page import render_btbs
from app.api.research_page import render_research
from app.api.btrs_page import VERDICTS, render_btrs
from app.api.btes_page import render_btes
from app.api.readiness import render_readiness
from app.api.btps_page import render_btps
from app.api.environment_page import render_environment
from app.api.setup_page import apply_setup, plain_setup_error, render_setup
from app.api.btbs_read import equity as btbs_equity
from app.api.btbs_read import list_runs as btbs_runs
from app.api.btbs_read import manifests as btbs_manifests
from app.api.btbs_read import metric_values as btbs_metric_values
from app.api.btbs_read import metrics as btbs_metrics
from app.api.btbs_read import run_row as btbs_run
from app.api.btbs_read import trades as btbs_trades
from app.api.btbs_read import warnings as btbs_warnings
from app.api.btss_page import render_btss
from app.api.btss_settings import (
    append_settings,
    compare_settings,
    evaluation_readiness,
    history_settings,
    list_settings,
    parameters_of,
    read_settings,
    select_settings,
    validate_settings,
    write_settings,
)
from app.api.btss_settings_page import (
    apply_learning_post,
    apply_settings_post,
    render_compare,
    render_learning,
    render_library,
    render_settings,
)
from app.api.btss_read import (
    ACTIONS,
    STATUSES,
    checkpoint as strategy_checkpoint,
    dump_row,
    factors as signal_factors,
    history as signal_history,
    outcomes as signal_outcomes,
    runs as strategy_runs,
    signals as strategy_signals,
    strategies as strategy_rows,
    versions as strategy_versions,
)
from app.api import layout
from app.api.auth_web import _form, _same_origin, install_auth
from app.api.desk_contract import (
    CandlePage,
    CoveragePage,
    DeskNames,
    MarketPin,
    MarketScreenPage,
    RankingDetail,
    SignalFactorPage,
    SignalPage,
    TaoUsdQuote,
    pin_document,
)
from app.api.tao_usd import quote_document
from app.auth.service import CURRENT, Authenticator
from app.config.loader import environment_name, load_config
from app.core.errors import ConfigError
from app.paper.audit import confirmed, review_actor
from app.paper.database import STORE_PAPER, database_name, store_for_mode
from app.paper.settings import apply_settings_form
from app.paper.worker import require_test_database
from app.strategy.configuration import load_configuration
from app.strategy.validation import (
    approve_strategy,
    reject_signal,
    request_review,
    revoke_signal,
    revoke_strategy,
    validate_signal,
)
from app.analytics.scoring import IDENTITY_VERSION, SCORE_VERSION
from app.application.market_screen import market_screen
from app.application.screening import screen, screen_one
from app.infrastructure.market_screen import SqlMarketScreen
from app.infrastructure.screening import SqlScreeningReader
from app.monitoring.health import CHECKPOINT_STALL, HEARTBEAT_STALE
from app.api.dashboard import render_dashboard
from app.api.home import render_home
from app.database.models import (
    AnalysisAlert,
    Block,
    CapitalFlow,
    CollectionCheckpoint,
    MarketCandle,
    LiquidityEstimate,
    MarketOverview,
    MarketRegime,
    Subnet,
    SubnetAnalysisSnapshot,
    SubnetCorrelation,
    SubnetLifecycle,
    TechnicalIndicator,
    WhaleEvent,
)

WINDOWS = {"5m", "15m", "1h", "4h", "24h", "7d", "30d"}
DESK_BUILD = Path(__file__).resolve().parents[2] / "desk" / "build"
STREAMS = {
    "overview": "analytics_market_overviews",
    "analysis": "analytics_subnet_analysis",
    "indicators": "analytics_indicators",
    "flows": "analytics_flows",
    "whales": "analytics_whales",
    "liquidity": "analytics_liquidity",
    "correlations": "analytics_correlations",
    "regimes": "analytics_regimes",
    "scores": "analytics_scores",
    "alerts": "analytics_alerts",
}


def create_app(
    session_factory: Callable[[], Session],
    *,
    auth: Authenticator | None,
    close_sessions: bool = True,
    paper_factory: Callable[[], Session] | None = None,
    paper_error: str | None = None,
    research_factory: Callable[[], Session] | None = None,
) -> FastAPI:
    """`auth=None` turns sign-in off and is meant for the test suite only."""
    app = FastAPI(title="BTAS")
    app.state.paper_factory = paper_factory
    app.state.paper_error = paper_error
    install_auth(app, auth, session_factory, close_sessions=close_sessions, pages=True)

    def open_paper() -> Session | None:
        factory = app.state.paper_factory
        if factory is None:
            return None
        return factory()

    def close_paper(extra: Session | None, research: Session) -> None:
        if extra is not None and extra is not research:
            extra.close()

    def sessions() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            if close_sessions:
                session.close()

    def research_sessions() -> Iterator[Session]:
        """Backtests and historical simulations stay on the research database."""
        factory = research_factory or session_factory
        session = factory()
        try:
            yield session
        finally:
            if close_sessions:
                session.close()

    def require(session: Session, consistent: bool, stream: str) -> JSONResponse | CollectionCheckpoint:
        if consistent and session.scalars(
            select(CollectionCheckpoint.stream).where(CollectionCheckpoint.stream.like("analytics_%"))
        ).first() is None:
            return error(503, "not_ready", "No analytics checkpoint")
        checkpoint = session.get(CollectionCheckpoint, stream)
        if checkpoint is None:
            return error(409, "coverage_gap", f"No checkpoint for {stream}", {"stream": stream})
        return checkpoint

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return error(422, "validation", "Request validation failed", {"errors": jsonable_encoder(exc.errors())})

    @app.get("/", response_class=HTMLResponse)
    def home(session: Session = Depends(sessions)) -> HTMLResponse:
        return HTMLResponse(render_home(session))

    @app.get("/paper", response_class=HTMLResponse)
    def paper_alias() -> RedirectResponse:
        return RedirectResponse("/btps", status_code=307)

    @app.get("/signals", response_class=HTMLResponse)
    def signals_alias() -> RedirectResponse:
        return RedirectResponse("/btss", status_code=307)

    @app.get("/backtests", response_class=HTMLResponse)
    def backtests_alias() -> RedirectResponse:
        return RedirectResponse("/btbs", status_code=307)

    @app.get("/v1/market/overview")
    def overview(
        window: str,
        limit: int = Query(100, ge=1, le=1000),
        cursor: str | None = None,
        sort: str = "bucket_start",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if window not in WINDOWS:
            return error(400, "invalid_argument", "Unknown window", {"window": window})
        if sort != "bucket_start":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["overview"])
        if isinstance(gate, JSONResponse):
            return gate
        query = select(MarketOverview).where(MarketOverview.window == window).order_by(MarketOverview.bucket_start.desc())
        decoded = _cursor(cursor)
        if isinstance(decoded, JSONResponse):
            return decoded
        if decoded is not None:
            query = query.where(MarketOverview.bucket_start < datetime.fromisoformat(decoded))
        rows = session.scalars(query.limit(limit + 1)).all()
        return _page(rows, limit, "bucket_start", gate)

    @app.get("/v1/subnets/{netuid}/analysis")
    def subnet_analysis(netuid: int, consistent: bool = True, session: Session = Depends(sessions)) -> JSONResponse:
        gate = require(session, consistent, STREAMS["analysis"])
        if isinstance(gate, JSONResponse):
            return gate
        lifecycle = session.scalars(
            select(SubnetLifecycle).where(SubnetLifecycle.netuid == netuid, SubnetLifecycle.ended_block.is_(None))
        ).first()
        if lifecycle is None:
            return error(404, "not_found", f"No open lifecycle for netuid {netuid}")
        row = session.scalars(
            select(SubnetAnalysisSnapshot)
            .where(SubnetAnalysisSnapshot.lifecycle_id == lifecycle.id)
            .order_by(SubnetAnalysisSnapshot.as_of_block.desc())
        ).first()
        if row is None:
            return error(409, "coverage_gap", "Lifecycle has no analysis snapshot", {"lifecycle_id": lifecycle.id})
        return JSONResponse({"row": _dump(row), "coverage": _coverage(gate)})

    @app.get("/v1/indicators")
    def indicators(
        lifecycle_id: int,
        interval: str,
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "bucket_start",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if interval not in WINDOWS and interval != "1m":
            return error(400, "invalid_argument", "Unknown interval", {"interval": interval})
        if sort != "bucket_start":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["indicators"])
        if isinstance(gate, JSONResponse):
            return gate
        rows = session.scalars(
            select(TechnicalIndicator)
            .where(TechnicalIndicator.lifecycle_id == lifecycle_id, TechnicalIndicator.interval == interval)
            .order_by(TechnicalIndicator.bucket_start.desc())
            .limit(limit)
        ).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None, "coverage": _coverage(gate)})

    @app.get("/v1/flows/analysis")
    def flows(
        lifecycle_id: int,
        interval: str = "5m",
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "bucket_start",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if sort != "bucket_start":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["flows"])
        if isinstance(gate, JSONResponse):
            return gate
        rows = session.scalars(
            select(CapitalFlow)
            .where(CapitalFlow.lifecycle_id == lifecycle_id, CapitalFlow.interval == interval)
            .order_by(CapitalFlow.bucket_start.desc())
            .limit(limit)
        ).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None, "coverage": _coverage(gate)})

    @app.get("/v1/whales/analysis")
    def whales(
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "block_number",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if sort != "block_number":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["whales"])
        if isinstance(gate, JSONResponse):
            return gate
        rows = session.scalars(select(WhaleEvent).order_by(WhaleEvent.block_number.desc()).limit(limit)).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None, "coverage": _coverage(gate)})

    @app.get("/v1/liquidity")
    def liquidity(
        lifecycle_id: int,
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "block_number",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if sort != "block_number":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["liquidity"])
        if isinstance(gate, JSONResponse):
            return gate
        rows = session.scalars(
            select(LiquidityEstimate)
            .where(LiquidityEstimate.lifecycle_id == lifecycle_id)
            .order_by(LiquidityEstimate.block_number.desc())
            .limit(limit)
        ).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None, "coverage": _coverage(gate)})

    @app.get("/v1/correlations")
    def correlations(
        basis: str = "alpha_tao",
        window: str = "5m",
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "as_of_block",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if window not in WINDOWS:
            return error(400, "invalid_argument", "Unknown window", {"window": window})
        if sort != "as_of_block":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["correlations"])
        if isinstance(gate, JSONResponse):
            return gate
        rows = session.scalars(
            select(SubnetCorrelation)
            .where(SubnetCorrelation.basis == basis, SubnetCorrelation.window == window)
            .order_by(SubnetCorrelation.as_of_block.desc())
            .limit(limit)
        ).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None, "coverage": _coverage(gate)})

    @app.get("/v1/regimes")
    def regimes(
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "as_of_block",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if sort != "as_of_block":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["regimes"])
        if isinstance(gate, JSONResponse):
            return gate
        rows = session.scalars(select(MarketRegime).order_by(MarketRegime.as_of_block.desc()).limit(limit)).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None, "coverage": _coverage(gate)})

    @app.get("/v1/rankings/opportunities")
    def rankings(
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "rank",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if sort != "rank":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        result = screen(
            SqlScreeningReader(session),
            stream=STREAMS["scores"],
            limit=limit,
            sort=sort,
            consistent=consistent,
            now=datetime.now(timezone.utc),
            stale_after=HEARTBEAT_STALE,
            stall_after=CHECKPOINT_STALL,
        )
        refused = _screen_error(result.status, STREAMS["scores"])
        if refused is not None:
            return refused
        return JSONResponse({"rows": list(result.rows), "next_cursor": None, "coverage": result.coverage})

    @app.get("/v1/market/screen", response_model=MarketScreenPage)
    def market_screen_route(
        block: int = Query(..., ge=0),
        version: str = Query(...),
        block_hash: str | None = None,
        limit: int = Query(100, ge=1, le=1000),
        cursor: str | None = None,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        result = market_screen(
            SqlMarketScreen(session),
            block=block,
            version=version,
            allowed_versions=frozenset({SCORE_VERSION, IDENTITY_VERSION}),
            block_hash=block_hash,
            limit=limit,
            cursor=cursor,
        )
        refused = _market_error(result.status)
        if refused is not None:
            return refused
        return JSONResponse(
            {
                "decision": result.decision,
                "counts": result.counts,
                "rows": list(result.rows),
                "next_cursor": result.next_cursor,
            }
        )

    @app.get("/v1/rankings/opportunities/{lifecycle_id}", response_model=RankingDetail)
    def ranking_detail(
        lifecycle_id: int,
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        result = screen_one(
            SqlScreeningReader(session),
            stream=STREAMS["scores"],
            lifecycle_id=lifecycle_id,
            consistent=consistent,
            now=datetime.now(timezone.utc),
            stale_after=HEARTBEAT_STALE,
            stall_after=CHECKPOINT_STALL,
        )
        refused = _screen_error(result.status, STREAMS["scores"], lifecycle_id)
        if refused is not None:
            return refused
        return JSONResponse(
            {"row": result.rows[0], "components": list(result.components), "coverage": result.coverage}
        )

    @app.get("/v1/alerts")
    def alerts(
        limit: int = Query(100, ge=1, le=1000),
        sort: str = "opened_at",
        consistent: bool = True,
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        if sort != "opened_at":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        gate = require(session, consistent, STREAMS["alerts"])
        if isinstance(gate, JSONResponse):
            return gate
        rows = session.scalars(
            select(AnalysisAlert)
            .where(AnalysisAlert.closed_at.is_(None))
            .order_by(AnalysisAlert.opened_at.desc())
            .limit(limit)
        ).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None, "coverage": _coverage(gate)})

    @app.get("/v1/strategies")
    def strategy_registry(session: Session = Depends(sessions)) -> JSONResponse:
        if strategy_checkpoint(session) is None:
            return error(503, "not_ready", "No strategy checkpoint")
        return JSONResponse({"rows": [dump_row(row) for row in strategy_rows(session)], "next_cursor": None})

    @app.get("/v1/strategies/{strategy_id}/versions")
    def strategy_version_rows(strategy_id: str, session: Session = Depends(sessions)) -> JSONResponse:
        if strategy_checkpoint(session) is None:
            return error(503, "not_ready", "No strategy checkpoint")
        rows = strategy_versions(session, strategy_id)
        if rows is None:
            return error(404, "not_found", "Strategy was not found")
        return JSONResponse({"rows": [dump_row(row) for row in rows], "next_cursor": None})

    @app.get("/v1/strategy-runs")
    def run_rows(session: Session = Depends(sessions)) -> JSONResponse:
        if strategy_checkpoint(session) is None:
            return error(503, "not_ready", "No strategy checkpoint")
        return JSONResponse({"rows": [dump_row(row) for row in strategy_runs(session)], "next_cursor": None})

    @app.get("/v1/signals", response_model=SignalPage)
    def signal_rows(
        lifecycle_id: int | None = None,
        action: str | None = None,
        strategy: str | None = None,
        status: str | None = None,
        as_of_from: str | None = None,
        as_of_to: str | None = None,
        cursor: str | None = None,
        limit: int = Query(default=50, ge=1, le=1000),
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        action = action or None
        strategy = strategy or None
        status = status or None
        as_of_from = as_of_from or None
        as_of_to = as_of_to or None
        if strategy_checkpoint(session) is None:
            return error(503, "not_ready", "No strategy checkpoint")
        if action is not None and action not in ACTIONS:
            return error(400, "invalid_argument", "Action is not a known signal action")
        if status is not None and status not in STATUSES:
            return error(400, "invalid_argument", "Status is not a known validation status")
        parsed = _cursor(cursor)
        if isinstance(parsed, JSONResponse):
            return parsed
        start = _time(as_of_from, "as_of_from")
        if isinstance(start, JSONResponse):
            return start
        end = _time(as_of_to, "as_of_to")
        if isinstance(end, JSONResponse):
            return end
        if start is not None and end is not None and start > end:
            return error(400, "invalid_argument", "The time range is reversed")
        rows, nxt = strategy_signals(
            session,
            lifecycle_id=lifecycle_id,
            action=action,
            strategy_id=strategy,
            status=status,
            as_of_from=start,
            as_of_to=end,
            cursor=parsed,
            limit=limit,
        )
        return JSONResponse({"rows": [dump_row(row) for row in rows], "next_cursor": nxt})

    @app.get("/v1/signals/{signal_id}/factors", response_model=SignalFactorPage)
    def factor_rows(signal_id: str, session: Session = Depends(sessions)) -> JSONResponse:
        return _signal_children(session, signal_id, signal_factors)

    @app.get("/v1/signals/{signal_id}/outcomes")
    def outcome_rows(signal_id: str, session: Session = Depends(sessions)) -> JSONResponse:
        return _signal_children(session, signal_id, signal_outcomes)

    @app.get("/v1/signals/{signal_id}/history")
    def history_rows(signal_id: str, session: Session = Depends(sessions)) -> JSONResponse:
        return _signal_children(session, signal_id, signal_history)

    @app.get("/btss", response_class=HTMLResponse)
    def btss_page(
        lifecycle_id: str | None = None,
        action: str | None = None,
        strategy: str | None = None,
        status: str | None = None,
        cursor: str | None = None,
        limit: int = Query(default=50, ge=1, le=1000),
        as_of_from: str | None = Query(default=None, alias="from"),
        as_of_to: str | None = Query(default=None, alias="to"),
        session: Session = Depends(sessions),
    ) -> HTMLResponse:
        action = action or None
        strategy = strategy or None
        status = status or None
        as_of_from = as_of_from or None
        as_of_to = as_of_to or None
        if action is not None and action not in ACTIONS:
            return HTMLResponse(_btss_error(400, "invalid_argument", "Action is not a known signal action"), status_code=400)
        if status is not None and status not in STATUSES:
            return HTMLResponse(_btss_error(400, "invalid_argument", "Status is not a known validation status"), status_code=400)
        if lifecycle_id:
            if not lifecycle_id.isdigit():
                return HTMLResponse(_btss_error(400, "invalid_argument", "Lifecycle is not an integer"), status_code=400)
            lifecycle_id = int(lifecycle_id)
        else:
            lifecycle_id = None
        parsed = _cursor(cursor)
        if isinstance(parsed, JSONResponse):
            return HTMLResponse(_btss_error(400, "invalid_argument", "Cursor is not readable"), status_code=400)
        start = _time(as_of_from, "from")
        if isinstance(start, JSONResponse):
            return HTMLResponse(_btss_error(400, "invalid_argument", "from is not a timestamp"), status_code=400)
        end = _time(as_of_to, "to")
        if isinstance(end, JSONResponse):
            return HTMLResponse(_btss_error(400, "invalid_argument", "to is not a timestamp"), status_code=400)
        if start is not None and end is not None and start > end:
            return HTMLResponse(_btss_error(400, "invalid_argument", "The time range is reversed"), status_code=400)
        status_code, body = render_btss(
            session,
            lifecycle_id=lifecycle_id,
            action=action,
            strategy_id=strategy,
            status=status,
            cursor=parsed,
            limit=limit,
            as_of_from=start,
            as_of_to=end,
        )
        return HTMLResponse(body, status_code=status_code)

    @app.get("/btss/settings", response_class=HTMLResponse)
    def btss_settings_page(session: Session = Depends(sessions)) -> HTMLResponse:
        return HTMLResponse(render_library(session))

    @app.get("/btss/settings/{name}", response_class=HTMLResponse)
    def btss_setting_page(name: str, session: Session = Depends(sessions)) -> HTMLResponse:
        try:
            return HTMLResponse(render_settings(session, name))
        except ConfigError as exc:
            return HTMLResponse(_btss_error(404, "not_found", str(exc)), status_code=404)

    @app.post("/btss/settings/{name}", response_class=HTMLResponse)
    async def btss_setting_post(name: str, request: Request, session: Session = Depends(sessions)) -> HTMLResponse:
        if not _same_origin(request):
            return HTMLResponse(_btss_error(403, "invalid_argument", "Settings request came from another site."), status_code=403)
        refused = _research_database(session)
        if refused is not None:
            return HTMLResponse(_btss_error(400, "invalid_argument", "The settings database must end with _test."), status_code=400)
        form = await _form(request)
        try:
            status, body = apply_settings_post(session, name, form)
        except (ConfigError, ValueError, json.JSONDecodeError) as exc:
            session.rollback()
            try:
                return HTMLResponse(render_settings(session, name, error=str(exc)), status_code=400)
            except ConfigError:
                return HTMLResponse(_btss_error(404, "not_found", str(exc)), status_code=404)
        if status >= 400:
            session.rollback()
            return HTMLResponse(body, status_code=status)
        session.commit()
        return HTMLResponse(body, status_code=status)

    @app.get("/btss/learning", response_class=HTMLResponse)
    def btss_learning_page(session: Session = Depends(sessions)) -> HTMLResponse:
        return HTMLResponse(render_learning(session))

    @app.post("/btss/learning", response_class=HTMLResponse)
    async def btss_learning_post(request: Request, session: Session = Depends(sessions)) -> HTMLResponse:
        if not _same_origin(request):
            return HTMLResponse(_btss_error(403, "invalid_argument", "Settings request came from another site."), status_code=403)
        if _research_database(session) is not None:
            return HTMLResponse(_btss_error(400, "invalid_argument", "The settings database must end with _test."), status_code=400)
        form = await _form(request)
        try:
            status, body = apply_learning_post(session, form)
        except (ConfigError, ValueError) as exc:
            session.rollback()
            return HTMLResponse(render_learning(session, error=str(exc)), status_code=400)
        if status >= 400:
            session.rollback()
        else:
            session.commit()
        return HTMLResponse(body, status_code=status)

    @app.get("/btss/compare", response_class=HTMLResponse)
    def btss_compare_page(session: Session = Depends(sessions)) -> HTMLResponse:
        return HTMLResponse(render_compare(session))

    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard(
        window: str = "5m",
        lifecycle_id: str | None = None,
        min_tao_reserve: str | None = None,
        sort: str = "rank",
        refresh: str | None = None,
        session: Session = Depends(sessions),
    ) -> HTMLResponse:
        status, body = render_dashboard(
            session,
            window=window,
            lifecycle_id=lifecycle_id,
            min_tao_reserve=min_tao_reserve,
            sort=sort,
            refresh=refresh,
        )
        return HTMLResponse(body, status_code=status)

    @app.get("/v1/backtests")
    def backtests(
        limit: int = Query(100, ge=1, le=1000),
        cursor: str | None = None,
        sort: str = "id",
        started_from: str | None = None,
        started_to: str | None = None,
        strategy: str | None = None,
        status: str | None = None,
        netuid: int | None = None,
        session: Session = Depends(research_sessions),
    ) -> JSONResponse:
        if sort != "id":
            return error(400, "invalid_argument", "Unknown sort", {"sort": sort})
        decoded = _cursor(cursor)
        if isinstance(decoded, JSONResponse):
            return decoded
        cursor_id = None
        if decoded is not None:
            try:
                cursor_id = int(decoded)
            except ValueError:
                return error(400, "invalid_argument", "Cursor is not readable")
        start = _time(started_from)
        if isinstance(start, JSONResponse):
            return start
        end = _time(started_to)
        if isinstance(end, JSONResponse):
            return end
        rows, nxt = btbs_runs(
            session, limit=limit, cursor_id=cursor_id, started_from=start, started_to=end, strategy=strategy, status=status, netuid=netuid
        )
        return JSONResponse(
            {
                "rows": [dump_row(row) for row in rows],
                "next_cursor": None if nxt is None else _encode_cursor(str(nxt)),
                "simulation": True,
            }
        )

    @app.get("/v1/backtests/compare")
    def compare_backtests(left: int, right: int, session: Session = Depends(research_sessions)) -> JSONResponse:
        first = btbs_run(session, left)
        second = btbs_run(session, right)
        if first is None or second is None:
            return error(404, "not_found", "Run was not found")
        controls = {(run.from_block, run.to_block, tuple(run.netuids or ()), run.initial_capital_rao, run.order_size_rao) for run in (first, second)}
        values = btbs_metric_values(session, [first.id, second.id])
        runs = [{**dump_row(run), "metrics": jsonable_encoder(values[run.id])} for run in (first, second)]
        return JSONResponse({"simulation": True, "ranked": None, "controls_match": len(controls) == 1, "runs": runs})

    @app.get("/v1/backtests/{run_id}")
    def backtest_detail(run_id: int, session: Session = Depends(research_sessions)) -> JSONResponse:
        row = btbs_run(session, run_id)
        if row is None:
            return error(404, "not_found", "Run was not found")
        payload = dump_row(row)
        payload["simulation"] = True
        return JSONResponse(payload)

    @app.get("/v1/backtests/{run_id}/metrics")
    def backtest_metrics(run_id: int, session: Session = Depends(research_sessions)) -> JSONResponse:
        return _btbs_child(session, run_id, btbs_metrics)

    @app.get("/v1/backtests/{run_id}/equity")
    def backtest_equity(run_id: int, session: Session = Depends(research_sessions)) -> JSONResponse:
        return _btbs_child(session, run_id, btbs_equity)

    @app.get("/v1/backtests/{run_id}/trades")
    def backtest_trades(run_id: int, session: Session = Depends(research_sessions)) -> JSONResponse:
        if btbs_run(session, run_id) is None:
            return error(404, "not_found", "Run was not found")
        return JSONResponse({"rows": btbs_trades(session, run_id), "next_cursor": None, "simulation": True})

    @app.get("/v1/backtests/{run_id}/warnings")
    def backtest_warnings(run_id: int, session: Session = Depends(research_sessions)) -> JSONResponse:
        return _btbs_child(session, run_id, btbs_warnings)

    @app.get("/v1/backtests/{run_id}/manifest")
    def backtest_manifest(run_id: int, session: Session = Depends(research_sessions)) -> JSONResponse:
        return _btbs_child(session, run_id, btbs_manifests)

    @app.get("/btbs", response_class=HTMLResponse)
    def btbs_page(
        run: str | None = None,
        strategy: str | None = None,
        status: str | None = None,
        netuid: str | None = None,
        compare: list[str] = Query(default=[]),
        started_from: str | None = Query(default=None, alias="from"),
        started_to: str | None = Query(default=None, alias="to"),
        session: Session = Depends(research_sessions),
    ) -> HTMLResponse:
        try:
            run_id = int(run) if run else None
            subnet = int(netuid) if netuid not in (None, "") else None
            selected = [int(value) for value in compare]
        except ValueError:
            return HTMLResponse(
                layout.page("Simulations", layout.state_block(400, "invalid_argument", "run, netuid, and compare take whole numbers."), active="/btbs"),
                status_code=400,
            )
        opened = _time(started_from or None, "from")
        closed = _time(started_to or None, "to")
        if isinstance(opened, JSONResponse) or isinstance(closed, JSONResponse):
            return HTMLResponse(
                layout.page("Simulations", layout.state_block(400, "invalid_argument", "from and to must be timestamps."), active="/btbs"),
                status_code=400,
            )
        status_code, body = render_btbs(
            session,
            run_id=run_id,
            strategy=strategy or None,
            status=status or None,
            netuid=subnet,
            started_from=opened,
            started_to=closed,
            compare=selected,
        )
        return HTMLResponse(body, status_code=status_code)

    @app.get("/btrs", response_class=HTMLResponse)
    def btrs_page(
        decision: str | None = None,
        verdict: str | None = None,
        session: Session = Depends(sessions),
    ) -> HTMLResponse:
        selected = verdict or None
        if selected not in (None, *VERDICTS):
            return HTMLResponse(
                layout.page("Risk", layout.state_block(400, "invalid_argument", "verdict must be APPROVE, REDUCE, or REJECT."), active="/btrs"),
                status_code=400,
            )
        status_code, body = render_btrs(session, decision_id=decision or None, verdict=selected)
        return HTMLResponse(body, status_code=status_code)

    @app.get("/btps", response_class=HTMLResponse)
    def btps_page(
        account: str | None = None,
        strategy: str | None = None,
        netuid: str | None = None,
        store: str | None = None,
        session: Session = Depends(research_sessions),
    ) -> HTMLResponse:
        try:
            account_id = int(account) if account else None
        except ValueError:
            return HTMLResponse(
                layout.page("Paper", layout.state_block(400, "invalid_argument", "account takes a whole number."), active="/btps"),
                status_code=400,
            )
        if store not in (None, "research", "paper"):
            return HTMLResponse(
                layout.page("Paper", layout.state_block(400, "invalid_argument", "store is research or paper."), active="/btps"),
                status_code=400,
            )
        subnet = None
        if netuid:
            try:
                subnet = int(netuid)
            except ValueError:
                return HTMLResponse(
                    layout.page("Paper", layout.state_block(400, "invalid_argument", "netuid takes a whole number."), active="/btps"),
                    status_code=400,
                )
        paper = open_paper()
        try:
            status_code, body = render_btps(
                session,
                account_id=account_id,
                strategy=strategy or None,
                netuid=subnet,
                paper=paper,
                store=store or "research",
                research_name=_database_label(session),
                paper_name=_database_label(paper),
                paper_error=app.state.paper_error,
            )
        finally:
            close_paper(paper, session)
        return HTMLResponse(body, status_code=status_code)

    @app.post("/paper/settings", response_class=HTMLResponse)
    async def paper_settings(request: Request, session: Session = Depends(research_sessions)) -> HTMLResponse:
        if not _same_origin(request):
            return HTMLResponse(
                layout.page("Paper", layout.state_block(403, "invalid_argument", "Settings request came from another site."), active="/btps"),
                status_code=403,
            )
        try:
            require_test_database(str(session.get_bind().url))
        except ConfigError as exc:
            return HTMLResponse(
                layout.page("Paper", layout.state_block(400, "invalid_argument", str(exc)), active="/btps"),
                status_code=400,
            )
        form = await _form(request)
        if not form and await request.body():
            status_code, body = render_btps(session, account_id=None, error="The settings form was too large.")
            return HTMLResponse(body, status_code=400)
        paper = open_paper()
        target: Session = session
        store_name = "research"
        try:
            try:
                target, store_name = _settings_target(session, paper, form.get("mode", ""), app.state.paper_error)
                require_test_database(str(target.get_bind().url))
                if form.get("arm") == "on":
                    confirmed(form, "arm")
                account = apply_settings_form(
                    target,
                    form,
                    load_config(require_database=False).quotes.sizes_tao,
                    datetime.now(timezone.utc),
                )
                target.commit()
            except ConfigError as exc:
                target.rollback()
                status_code, body = render_btps(
                    session,
                    account_id=_account_id(form),
                    error=str(exc),
                    form=form,
                    paper=paper,
                    store=store_name,
                    research_name=_database_label(session),
                    paper_name=_database_label(paper),
                    paper_error=app.state.paper_error,
                )
                return HTMLResponse(body, status_code=400)
        finally:
            close_paper(paper, session)
        return RedirectResponse(f"/btps?account={account.account_id}&store={store_name}", status_code=303)

    @app.post("/paper/review", response_class=HTMLResponse)
    async def paper_review(request: Request, session: Session = Depends(research_sessions)) -> HTMLResponse:
        if not _same_origin(request):
            return HTMLResponse(
                layout.page("Paper", layout.state_block(403, "invalid_argument", "Review request came from another site."), active="/btps"),
                status_code=403,
            )
        try:
            require_test_database(str(session.get_bind().url))
        except ConfigError as exc:
            return HTMLResponse(
                layout.page("Paper", layout.state_block(400, "invalid_argument", str(exc)), active="/btps"),
                status_code=400,
            )
        form = await _form(request)
        reviewed_at = datetime.now(timezone.utc)
        paper = open_paper()
        target: Session = session
        store_name = form.get("store", "") or "research"
        try:
            try:
                target, store_name = _review_target(session, paper, store_name, app.state.paper_error)
                require_test_database(str(target.get_bind().url))
                form["operator"] = review_actor(CURRENT.get())
                confirmed(form, form.get("action", ""))
                _apply_review(target, form, reviewed_at)
                target.commit()
            except ConfigError as exc:
                target.rollback()
                status_code, body = render_btps(
                    session,
                    account_id=_account_id(form),
                    error=str(exc),
                    form=form,
                    paper=paper,
                    store=store_name,
                    research_name=_database_label(session),
                    paper_name=_database_label(paper),
                    paper_error=app.state.paper_error,
                )
                return HTMLResponse(body, status_code=400)
        finally:
            close_paper(paper, session)
        account = form.get("account", "")
        location = f"/btps?account={account}&store={store_name}" if account.isdigit() else f"/btps?store={store_name}"
        return RedirectResponse(location, status_code=303)

    @app.get("/btes", response_class=HTMLResponse)
    def btes_page(order: str | None = None, session: Session = Depends(sessions)) -> HTMLResponse:
        status_code, body = render_btes(session, order_key=order or None)
        return HTMLResponse(body, status_code=status_code)

    @app.get("/readiness", response_class=HTMLResponse)
    def readiness_page(session: Session = Depends(sessions)) -> HTMLResponse:
        return HTMLResponse(render_readiness(session))

    @app.get("/v1/strategy-settings")
    def strategy_settings(session: Session = Depends(sessions)) -> JSONResponse:
        return JSONResponse(list_settings(session))

    @app.get("/v1/strategy-settings/{name}")
    def strategy_setting(name: str, session: Session = Depends(sessions)) -> JSONResponse:
        try:
            return JSONResponse(read_settings(session, name))
        except ConfigError as exc:
            return error(404, "not_found", str(exc))

    @app.post("/v1/strategy-settings/{name}/validate")
    async def strategy_setting_validate(name: str, request: Request) -> JSONResponse:
        body = await _json_object(request)
        if isinstance(body, JSONResponse):
            return body
        try:
            parameters = parameters_of(body)
            return JSONResponse(validate_settings(name, parameters))
        except ValueError:
            return error(400, "invalid_argument", "parameters must be an object and cannot set validation or execution")
        except ConfigError as exc:
            return error(400, "invalid_argument", str(exc))

    @app.post("/v1/strategy-settings/{name}")
    async def strategy_setting_save(name: str, request: Request, session: Session = Depends(sessions)) -> JSONResponse:
        try:
            bind = session.get_bind()
            target = bind.engine if isinstance(bind, Connection) else bind
            require_test_database(str(target.url))
        except ConfigError as exc:
            return error(400, "invalid_argument", str(exc))
        body = await _json_object(request)
        if isinstance(body, JSONResponse):
            return body
        try:
            parameters = parameters_of(body)
            hypothesis = body.get("hypothesis")
            origin = body.get("origin")
            if not isinstance(hypothesis, str) or not isinstance(origin, str):
                raise ConfigError("hypothesis and origin are required")
            document = write_settings(
                session,
                name,
                parameters,
                hypothesis=hypothesis,
                origin=origin,
                saved_at=datetime.now(timezone.utc),
            )
            session.commit()
        except ValueError:
            session.rollback()
            return error(400, "invalid_argument", "parameters must be an object and cannot set validation or execution")
        except ConfigError as exc:
            session.rollback()
            code = "signals_stored" if str(exc) == "signals_stored" else "invalid_argument"
            status = 409 if code == "signals_stored" else 400
            return error(status, code, str(exc))
        return JSONResponse(document)

    @app.post("/v1/strategy-settings/{name}/compare")
    async def strategy_setting_compare(name: str, request: Request, session: Session = Depends(sessions)) -> JSONResponse:
        body = await _json_object(request)
        if isinstance(body, JSONResponse):
            return body
        try:
            return JSONResponse(compare_settings(session, name, parameters_of(body)))
        except ValueError:
            return error(400, "invalid_argument", "parameters must be an object and cannot set validation or execution")
        except ConfigError as exc:
            return error(400, "invalid_argument", str(exc))

    @app.get("/v1/strategy-settings/{name}/history")
    def strategy_setting_history(name: str, session: Session = Depends(sessions)) -> JSONResponse:
        try:
            return JSONResponse(history_settings(session, name))
        except ConfigError as exc:
            return error(404, "not_found", str(exc))

    @app.post("/v1/strategy-settings/{name}/versions")
    async def strategy_setting_append(name: str, request: Request, session: Session = Depends(sessions)) -> JSONResponse:
        refused = _research_database(session)
        if refused is not None:
            return refused
        body = await _json_object(request)
        if isinstance(body, JSONResponse):
            return body
        try:
            parameters = parameters_of(body)
            hypothesis = body.get("hypothesis")
            origin = body.get("origin")
            if not isinstance(hypothesis, str) or not isinstance(origin, str):
                raise ConfigError("hypothesis and origin are required")
            document = append_settings(
                session,
                name,
                parameters,
                hypothesis=hypothesis,
                origin=origin,
                saved_at=datetime.now(timezone.utc),
            )
            session.commit()
        except ValueError:
            session.rollback()
            return error(400, "invalid_argument", "parameters must be an object and cannot set validation or execution")
        except ConfigError as exc:
            session.rollback()
            return error(400, "invalid_argument", str(exc))
        return JSONResponse(document)

    @app.post("/v1/strategy-settings/{name}/select")
    def strategy_setting_select(
        name: str, version_id: int | None = None, session: Session = Depends(sessions)
    ) -> JSONResponse:
        refused = _research_database(session)
        if refused is not None:
            return refused
        try:
            if version_id is None:
                stored = load_configuration(session, name)
                if stored is None:
                    return error(404, "not_found", "No saved configuration")
                version_id = stored.version_id
            document = select_settings(session, name, version_id, datetime.now(timezone.utc))
            session.commit()
        except ConfigError as exc:
            session.rollback()
            status = 404 if str(exc) == "version" or str(exc).startswith("unknown strategy") else 400
            code = "not_found" if status == 404 else "invalid_argument"
            return error(status, code, str(exc))
        return JSONResponse(document)

    @app.post("/v1/strategy-settings/{name}/evaluate")
    def strategy_setting_evaluate(name: str, session: Session = Depends(sessions)) -> JSONResponse:
        try:
            return JSONResponse(evaluation_readiness(session, name))
        except ConfigError as exc:
            return error(404, "not_found", str(exc))

    @app.get("/v1/coverage", response_model=CoveragePage)
    def coverage(consistent: bool = True, session: Session = Depends(sessions)) -> JSONResponse:
        if consistent and session.scalars(
            select(CollectionCheckpoint.stream).where(CollectionCheckpoint.stream.like("analytics_%"))
        ).first() is None:
            return error(503, "not_ready", "No analytics checkpoint")
        rows = session.scalars(
            select(CollectionCheckpoint).where(CollectionCheckpoint.stream.like("analytics_%"))
        ).all()
        return JSONResponse({"rows": [_dump(row) for row in rows], "next_cursor": None})

    @app.get("/v1/market/pin", response_model=MarketPin)
    def market_pin(session: Session = Depends(sessions)) -> JSONResponse:
        _readonly(session)
        row = session.scalars(select(Block).order_by(Block.block_number.desc()).limit(1)).first()
        if row is None:
            return error(404, "block_not_stored", "No stored block")
        return JSONResponse(pin_document(row.block_number, row.block_hash, row.block_time.isoformat()))

    @app.get("/v1/desk/tao-usd", response_model=TaoUsdQuote)
    def desk_tao_usd(session: Session = Depends(sessions)) -> JSONResponse:
        return JSONResponse(quote_document(session))

    @app.get("/v1/desk/names", response_model=DeskNames)
    def desk_names(session: Session = Depends(sessions)) -> JSONResponse:
        _readonly(session)
        rows = session.scalars(select(Subnet).order_by(Subnet.netuid)).all()
        return JSONResponse(
            {
                "rows": [
                    {"lifecycle_id": row.lifecycle_id, "netuid": row.netuid, "name": row.name}
                    for row in rows
                ]
            }
        )

    @app.get("/v1/candles", response_model=CandlePage)
    def desk_candles(
        basis: str,
        interval: str,
        lifecycle_id: int = Query(..., ge=1),
        limit: int = Query(300, ge=1, le=1000),
        start: str | None = None,
        end: str | None = None,
        order: str = "desc",
        session: Session = Depends(sessions),
    ) -> JSONResponse:
        start = start or None
        end = end or None
        if interval not in WINDOWS:
            return error(400, "invalid_argument", "Unknown interval", {"interval": interval})
        if order not in {"asc", "desc"}:
            return error(400, "invalid_argument", "Unknown order", {"order": order})
        if basis == "quote":
            return JSONResponse(
                {
                    "basis": "quote",
                    "interval": interval,
                    "items": [],
                    "note": "Quote candles are not stored. Spot and executed-trade candles stay separate.",
                }
            )
        if basis not in {"spot_state", "executed_trade"}:
            return error(400, "invalid_argument", "Unknown candle basis", {"basis": basis})
        opened = _time(start, "start")
        if isinstance(opened, JSONResponse):
            return opened
        closed = _time(end, "end")
        if isinstance(closed, JSONResponse):
            return closed
        if opened is not None and closed is not None and opened > closed:
            return error(400, "invalid_argument", "The time range is reversed")
        _readonly(session)
        statement = select(MarketCandle).where(
            MarketCandle.lifecycle_id == lifecycle_id,
            MarketCandle.interval == interval,
            MarketCandle.candle_basis == basis,
        )
        if opened is not None:
            statement = statement.where(MarketCandle.bucket_start >= opened)
        if closed is not None:
            statement = statement.where(MarketCandle.bucket_start <= closed)
        column = MarketCandle.bucket_start.asc() if order == "asc" else MarketCandle.bucket_start.desc()
        rows = session.scalars(statement.order_by(column).limit(limit)).all()
        return JSONResponse(
            {
                "basis": basis,
                "interval": interval,
                "items": [_candle_item(row) for row in rows],
                "note": None,
            }
        )

    @app.get("/favicon.svg", response_model=None)
    def favicon() -> Response:
        mark = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            '<rect width="32" height="32" rx="8" fill="#14b8a6"/>'
            '<text x="16" y="22" text-anchor="middle" font-family="system-ui,sans-serif" '
            'font-size="14" font-weight="700" fill="#ffffff">BT</text></svg>'
        )
        return Response(mark, media_type="image/svg+xml")

    @app.get("/environment", response_class=HTMLResponse)
    def environment_page(session: Session = Depends(sessions)) -> HTMLResponse:
        paper = open_paper()
        try:
            active = paper or session
            body = render_environment(
                active,
                environment=environment_name(),
                research_name=_database_label(session),
                paper_name=_database_label(paper) or _database_label(session),
            )
        finally:
            close_paper(paper, session)
        return HTMLResponse(body)

    @app.get("/setup", response_class=HTMLResponse)
    def setup_page(
        step: str | None = None,
        account: str | None = None,
        session: Session = Depends(sessions),
    ) -> HTMLResponse:
        paper = open_paper()
        try:
            view = render_setup(
                paper or session,
                step=step or "check",
                account_id=_optional_account(account),
                environment=environment_name(),
                research_name=_database_label(session),
                paper_name=_database_label(paper) or _database_label(session),
                config_dir=_paper_config_dir(),
                error=app.state.paper_error,
            )
        finally:
            close_paper(paper, session)
        return HTMLResponse(view.body, status_code=view.status)

    @app.post("/setup", response_class=HTMLResponse)
    async def setup_post(request: Request, session: Session = Depends(sessions)) -> HTMLResponse:
        if not _same_origin(request):
            return HTMLResponse(
                layout.page("Setup", layout.state_block(403, "invalid_argument", "Setup request came from another site."), active="/setup"),
                status_code=403,
            )
        if app.state.paper_error:
            return HTMLResponse(
                layout.page("Setup", layout.state_block(400, "invalid_argument", app.state.paper_error), active="/setup"),
                status_code=400,
            )
        form = await _form(request)
        paper = open_paper()
        target = paper or session
        try:
            require_test_database(str(target.get_bind().url))
            view = apply_setup(target, form, datetime.now(timezone.utc), _paper_config_dir())
            if view.redirect is None:
                target.rollback()
            else:
                target.commit()
        except ConfigError as exc:
            target.rollback()
            view = render_setup(
                target,
                step=form.get("step", "check"),
                account_id=_optional_account(form.get("account")),
                error=plain_setup_error(str(exc)),
                config_dir=_paper_config_dir(),
            )
        finally:
            close_paper(paper, session)
        if view.redirect:
            return RedirectResponse(view.redirect, status_code=303)
        return HTMLResponse(view.body, status_code=view.status)

    @app.get("/research", response_class=HTMLResponse)
    def research_screen(request: Request, session: Session = Depends(sessions)) -> HTMLResponse:
        from app.api.data_source import source_line
        from app.api.research_page import screen_from_row
        from app.application.model_client import fingerprint, identity_changed, key_present
        from app.application.research_store import latest_evaluation, latest_warehouse_ranking
        from app.config.loader import environment_value, load_config

        agent = load_config(require_database=False).research_agent
        try:
            row = latest_warehouse_ranking(session.connection())
            stored = latest_evaluation(session.connection())
            stale = True if stored is None else identity_changed(dict(stored["fingerprint"]), fingerprint(agent))
        except Exception:
            session.rollback()
            row, stale = None, True
        principal = getattr(request.state, "principal", None)
        fields = screen_from_row(row)
        body = render_research(
            ranking_decision=fields["ranking_decision"],
            ranking_source=fields["ranking_source"],
            model=agent.model,
            config_version=agent.config_version,
            key_present=key_present(
                {
                    "BTIS_XAI_API_KEY": environment_value("BTIS_XAI_API_KEY") or "",
                    "XAI_API_KEY": environment_value("XAI_API_KEY") or "",
                }
            ),
            provider=agent.provider,
            api_style=agent.api_style,
            base_url=agent.base_url,
            preregistration_sha256=fields["preregistration_sha256"],
            chain_settings_version=fields["chain_settings_version"],
            score_revision=fields["score_revision"],
            evaluation_stale=stale,
            can_edit=bool(principal is not None and principal.is_admin),
            source_note=source_line(session, kind="live"),
        )
        return HTMLResponse(body)

    @app.post("/research/settings", response_class=HTMLResponse)
    async def research_settings(request: Request, session: Session = Depends(sessions)) -> HTMLResponse:
        from pathlib import Path

        from app.infrastructure.model_settings import commit_change
        from app.config.loader import load_config

        if not _same_origin(request):
            return HTMLResponse(layout.page("Research", "<p>Request came from another site.</p>", active="/research"), status_code=403)
        principal = getattr(request.state, "principal", None)
        form = await _form(request)
        agent = load_config(require_database=False).research_agent
        changes = {}
        for key in ("model", "provider", "base_url", "api_style", "temperature", "max_tokens"):
            if form.get(key, "").strip():
                changes[key] = form[key].strip()
        if "temperature" in changes:
            changes["temperature"] = float(changes["temperature"])
        if "max_tokens" in changes:
            changes["max_tokens"] = int(changes["max_tokens"])
        import os

        override_name = os.environ.get("BTIS_RESEARCH_AGENT_FILE", "").strip()
        override = Path(override_name) if override_name else None
        result = commit_change(
            agent,
            changes,
            actor=principal.username if principal is not None else "unknown",
            at="request",
            is_admin=bool(principal is not None and principal.is_admin),
            override_path=override,
            connection=None if principal is None or not principal.is_admin else session.connection(),
        )
        if result["saved"]:
            session.commit()
            target = "/research"
            return RedirectResponse(target, status_code=303)
        session.rollback()
        return HTMLResponse(
            layout.page("Research", "<p>Settings are disabled. Sign in as an admin to change the model.</p>", active="/research"),
            status_code=403,
        )

    @app.get("/desk", response_model=None)
    def desk_page() -> FileResponse | HTMLResponse:
        return _desk_file("index.html")

    @app.get("/desk/{asset:path}", response_model=None)
    def desk_asset(asset: str) -> FileResponse | HTMLResponse:
        # `/desk/` has an empty path. Serve the index so `/desk/#/kit` keeps its hash.
        if asset in {"", "/"}:
            return _desk_file("index.html")
        return _desk_file(asset)

    return app


def _optional_account(value: str | None) -> int | None:
    if value and value.isdigit():
        return int(value)
    return None


def _paper_config_dir():
    from pathlib import Path

    return Path.home() / ".config" / "btis"


def _settings_target(research: Session, paper: Session | None, mode: str, paper_error: str | None) -> tuple[Session, str]:
    """Follow new blocks is written on the paper session. Replay stays on the research session."""
    store = store_for_mode(mode)
    if store != STORE_PAPER:
        return research, store
    if paper_error:
        raise ConfigError(paper_error)
    if paper is None:
        return research, store
    return paper, store


def _review_target(research: Session, paper: Session | None, store: str, paper_error: str | None) -> tuple[Session, str]:
    """Approval and validation use the database of the account that was opened."""
    if store != STORE_PAPER:
        if store not in {"", "research"}:
            raise ConfigError("store")
        return research, "research"
    if paper_error:
        raise ConfigError(paper_error)
    if paper is None:
        return research, STORE_PAPER
    return paper, STORE_PAPER


def _database_label(session: Session | None) -> str:
    """Database name for the page. A password in the URL is not included."""
    if session is None:
        return ""
    try:
        bind = session.get_bind()
        target = bind.engine if isinstance(bind, Connection) else bind
        return database_name(str(target.url))
    except Exception:
        return ""


def _signal_ids(form: dict[str, str]) -> list[str]:
    raw = form.get("signal_ids") or form.get("signal_id") or ""
    seen: list[str] = []
    for part in raw.replace(",", "\n").split("\n"):
        item = part.strip()
        if item and item not in seen:
            seen.append(item)
    return seen


def _account_id(form: dict[str, str]) -> int | None:
    raw = form.get("account", "")
    return int(raw) if raw.isdigit() else None


def _review_expiry(form: dict[str, str], reviewed_at: datetime) -> datetime:
    raw = (form.get("expires_at") or "").strip()
    if raw:
        expiry = _time(raw, "expires_at")
        if not isinstance(expiry, datetime):
            raise ConfigError("expiry")
        return expiry
    preset = form.get("expiry_preset") or ""
    if preset == "1h":
        return reviewed_at + timedelta(hours=1)
    if preset == "24h":
        return reviewed_at + timedelta(hours=24)
    raise ConfigError("expiry")


def _apply_review(session: Session, form: dict[str, str], reviewed_at: datetime) -> None:
    action = form.get("action", "")
    operator = form.get("operator", "")
    evidence = form.get("evidence", "")
    if action in {"approve", "revoke_strategy"}:
        try:
            version_id = int(form.get("version_id", ""))
        except ValueError:
            raise ConfigError("version_id") from None
        if action == "approve":
            approve_strategy(session, version_id, operator, evidence, reviewed_at)
        else:
            revoke_strategy(session, version_id, operator, evidence, reviewed_at)
        return
    signal_id = form.get("signal_id", "")
    if action == "request":
        request_review(session, signal_id, operator, reviewed_at)
        return
    if action == "reject":
        reject_signal(session, signal_id, operator, reviewed_at)
        return
    if action == "revoke_signal":
        revoke_signal(session, signal_id, operator, reviewed_at)
        return
    if action == "validate":
        expiry = _review_expiry(form, reviewed_at)
        ids = _signal_ids(form)
        if not ids:
            raise ConfigError("signal_id")
        for one_id in ids:
            validate_signal(session, one_id, operator, expiry, reviewed_at)
        return
    raise ConfigError("action")


def _signal_children(session: Session, signal_id: str, loader: Callable[..., Any]) -> JSONResponse:
    if strategy_checkpoint(session) is None:
        return error(503, "not_ready", "No strategy checkpoint")
    rows = loader(session, signal_id)
    if rows is None:
        return error(404, "not_found", "Signal was not found")
    return JSONResponse({"rows": [dump_row(row) for row in rows], "next_cursor": None})


def _btbs_child(session: Session, run_id: int, loader: Callable[..., Any]) -> JSONResponse:
    if btbs_run(session, run_id) is None:
        return error(404, "not_found", "Run was not found")
    return JSONResponse(
        {"rows": [dump_row(row) for row in loader(session, run_id)], "next_cursor": None, "simulation": True}
    )


def _encode_cursor(value: str) -> str:
    return base64.urlsafe_b64encode(json.dumps({"v": value}).encode()).decode()


def _time(value: str | None, field: str = "as_of_from") -> datetime | None | JSONResponse:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return error(400, "invalid_argument", f"{field} is not a timestamp")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _btss_error(status: int, code: str, message: str) -> str:
    return layout.page("Signals", layout.state_block(status, code, message), active="/btss")


def _research_database(session: Session) -> JSONResponse | None:
    try:
        bind = session.get_bind()
        target = bind.engine if isinstance(bind, Connection) else bind
        require_test_database(str(target.url))
    except ConfigError as exc:
        return error(400, "invalid_argument", str(exc))
    return None


async def _json_object(request: Request) -> dict[str, Any] | JSONResponse:
    try:
        body = await request.json()
    except Exception:
        return error(400, "invalid_argument", "Request body must be a JSON object")
    if not isinstance(body, dict):
        return error(400, "invalid_argument", "Request body must be a JSON object")
    return body


def _market_error(status: str) -> JSONResponse | None:
    if status == "unsupported_version":
        return error(400, "unsupported_version", "Score version is not the stored scoring method")
    if status == "invalid_limit":
        return error(400, "invalid_argument", "Limit must be at least 1")
    if status == "invalid_cursor":
        return error(400, "invalid_argument", "Cursor is not readable")
    if status == "block_not_stored":
        return error(404, "not_found", "Block is not stored")
    if status == "hash_mismatch":
        return error(409, "hash_mismatch", "Block hash does not match the stored block")
    return None


def _screen_error(status: str, stream: str, lifecycle_id: int | None = None) -> JSONResponse | None:
    if status == "invalid_sort":
        return error(400, "invalid_argument", "Unknown sort", {"sort": "rank"})
    if status == "not_ready":
        return error(503, "not_ready", "No analytics checkpoint")
    if status == "coverage_gap":
        return error(409, "coverage_gap", f"No checkpoint for {stream}", {"stream": stream})
    if status == "not_found":
        return error(404, "not_found", f"No score for lifecycle {lifecycle_id}")
    return None


def _readonly(session: Session) -> None:
    session.autoflush = False
    if not session.in_transaction():
        session.connection().exec_driver_sql("SET TRANSACTION READ ONLY")


def _candle_item(row: MarketCandle) -> dict[str, Any]:
    def rao(value: Decimal | None) -> str | None:
        return None if value is None else str(value)

    return {
        "basis": row.candle_basis,
        "interval": row.interval,
        "bucket_start": row.bucket_start.isoformat(),
        "lifecycle_id": row.lifecycle_id,
        "open_price_rao": rao(row.open_price_rao),
        "high_price_rao": rao(row.high_price_rao),
        "low_price_rao": rao(row.low_price_rao),
        "close_price_rao": rao(row.close_price_rao),
    }


def _desk_file(asset: str) -> FileResponse | HTMLResponse:
    root = DESK_BUILD.resolve()
    target = (root / asset).resolve()
    if not target.is_file() or (target != root and root not in target.parents):
        return HTMLResponse("Market desk file is missing.", status_code=404)
    return FileResponse(target)


def error(status: int, code: str, message: str, details: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": details or {}}},
        status_code=status,
    )


def _page(rows: list[Any], limit: int, field: str, checkpoint: CollectionCheckpoint) -> JSONResponse:
    page = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        next_cursor = base64.urlsafe_b64encode(
            json.dumps({"v": getattr(page[-1], field).isoformat()}).encode()
        ).decode()
    return JSONResponse({"rows": [_dump(row) for row in page], "next_cursor": next_cursor, "coverage": _coverage(checkpoint)})


def _cursor(value: str | None) -> str | JSONResponse | None:
    if value is None:
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(value.encode()))
        cursor = payload["v"]
    except (KeyError, ValueError, json.JSONDecodeError):
        return error(400, "invalid_argument", "Cursor is not readable")
    if not isinstance(cursor, str):
        return error(400, "invalid_argument", "Cursor is not readable")
    return cursor


def _coverage(checkpoint: CollectionCheckpoint) -> dict[str, Any]:
    return {"stream": checkpoint.stream, "last_block": checkpoint.last_block}


def _dump(row: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for column in row.__table__.columns:
        value = getattr(row, column.name)
        if isinstance(value, Decimal):
            value = str(value)
        elif isinstance(value, datetime):
            value = value.isoformat()
        payload[column.name] = value
    return payload
