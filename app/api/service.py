"""FastAPI read model over the warehouse."""

from __future__ import annotations

from datetime import datetime

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.api.auth_web import install_auth
from app.api.serialize import decode_cursor, encode_cursor, rao, ratio, utc
from app.auth.service import Authenticator
from app.config.settings import Settings
from app.core.errors import QualityError
from app.database.models import (
    AlphaPriceHistory,
    Block,
    CapitalFlow,
    CollectionCheckpoint,
    CollectionJob,
    DataQualityIssue,
    DataQualityReport,
    MarketAnomaly,
    MarketCandle,
    RuntimeUpgrade,
    Subnet,
    SubnetLifecycle,
    SubnetPoolSnapshot,
    SystemHealth,
    TechnicalIndicator,
    TradingFeature,
    WalletBalanceSnapshot,
    WalletStakePosition,
    WalletTransaction,
    WhaleEvent,
)

RESEARCH = "Research signals. Not trading instructions."
SORTS = {
    "subnets": {"netuid", "as_of_block"},
    "candles": {"bucket_start"},
    "whales": {"event_time"},
    "flows": {"bucket_start"},
    "anomalies": {"opened_at"},
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


def bind_address(settings: Settings) -> tuple[str, int]:
    return settings.api.host, settings.api.port


def create_app(settings: Settings | None = None, *, auth: Authenticator | None) -> FastAPI:
    """`auth=None` turns sign-in off and is meant for the test suite only. /health stays public."""
    app = FastAPI(title="BTIS", version="0.1.0", docs_url="/docs", openapi_url="/openapi.json")
    app.state.settings = settings
    app.state.close_sessions = True
    if settings is not None and settings.database_url_reader:
        engine = create_engine(settings.database_url_reader)
        app.state.engine = engine
        app.state.session_factory = lambda: Session(engine)

    def auth_session() -> Session:
        factory = getattr(app.state, "session_factory", None)
        if factory is None:
            raise ApiError(503, "not_ready", "BTIS_DATABASE_URL_READER is not set")
        return factory()

    install_auth(app, auth, auth_session, pages=False, public=("/health",))

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.exception_handler(QualityError)
    async def bad_cursor(_request: Request, exc: QualityError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "invalid_argument", "message": str(exc), "details": {}}},
        )

    def db(request: Request):
        session = getattr(request.app.state, "session_factory", None)
        if session is None:
            raise ApiError(503, "not_ready", "BTIS_DATABASE_URL_READER is not set")
        session = session()
        try:
            yield session
        finally:
            if request.app.state.close_sessions:
                session.close()

    def limit_of(limit: int = Query(100)) -> int:
        if limit < 1 or limit > 1000:
            raise ApiError(400, "invalid_argument", "limit must be from 1 to 1000")
        return limit

    def sort_of(route: str, sort: str | None) -> str | None:
        if sort is None:
            return None
        if sort not in SORTS[route]:
            raise ApiError(400, "invalid_argument", f"unknown sort {sort}")
        return sort

    def require_checkpoint(session: Session, consistent: bool) -> CollectionCheckpoint | None:
        row = session.scalars(
            select(CollectionCheckpoint).where(CollectionCheckpoint.stream.like("analytics_%")).limit(1)
        ).first()
        if consistent and row is None:
            raise ApiError(503, "not_ready", "the read model has no analytics checkpoint yet")
        return row

    @app.get("/health")
    def health(session: Session = Depends(db)) -> dict:
        try:
            session.connection().exec_driver_sql("SELECT 1")
        except Exception as exc:
            raise ApiError(503, "not_ready", "the database could not be read") from exc
        sample = session.scalars(select(SystemHealth).order_by(SystemHealth.sampled_at.desc())).first()
        return {
            "status": "ok",
            "chain_connected": None if sample is None else sample.chain_connected,
            "lag_blocks": None if sample is None or sample.lag_blocks is None else int(sample.lag_blocks),
        }

    @app.get("/collection/status")
    def collection_status(session: Session = Depends(db), consistent: bool = True) -> dict:
        checkpoint = require_checkpoint(session, consistent)
        checkpoints = [
            {
                "stream": row.stream,
                "last_block": row.last_block,
                "last_error": None,
            }
            for row in session.scalars(select(CollectionCheckpoint)).all()
        ]
        jobs = [
            {"id": row.id, "source": row.source, "kind": row.kind, "status": row.status, "cursor": row.cursor}
            for row in session.scalars(select(CollectionJob)).all()
        ]
        upgrades = [
            {
                "code_updated_block": row.code_updated_block,
                "first_block": row.first_block,
                "from_spec": row.from_spec,
                "to_spec": row.to_spec,
                "spec_name": row.spec_name,
                "source": row.source,
            }
            for row in session.scalars(select(RuntimeUpgrade).order_by(RuntimeUpgrade.id)).all()
        ]
        return {
            "checkpoint": None if checkpoint is None else checkpoint.stream,
            "checkpoints": checkpoints,
            "jobs": jobs,
            "runtime_upgrades": upgrades,
        }

    @app.get("/subnets")
    def subnets(
        session: Session = Depends(db),
        market_kind: str = "alpha_amm",
        limit: int = Depends(limit_of),
        cursor: str | None = None,
        sort: str | None = None,
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        chosen = sort_of("subnets", sort)
        if market_kind not in {"alpha_amm", "root", "all"}:
            raise ApiError(400, "invalid_argument", "market_kind must be alpha_amm, root, or all")
        query = select(Subnet)
        if market_kind != "all":
            query = query.where(Subnet.market_kind == market_kind)
        column = Subnet.as_of_block if chosen in {None, "as_of_block"} else Subnet.netuid
        if cursor:
            query = query.where(column < int(decode_cursor(cursor)))
        rows = session.scalars(query.order_by(column.desc()).limit(limit + 1)).all()
        items, extra = _trim(rows, limit)
        return {
            "items": [_subnet(row) for row in items],
            "next_cursor": None if extra is None else encode_cursor(int(getattr(extra, column.key))),
        }

    @app.get("/subnets/{netuid}")
    def subnet_detail(
        netuid: int,
        session: Session = Depends(db),
        include: str | None = None,
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        row = session.get(Subnet, netuid)
        lifecycle = session.scalars(
            select(SubnetLifecycle).where(SubnetLifecycle.netuid == netuid).order_by(SubnetLifecycle.id.desc())
        ).first()
        if row is None and lifecycle is None:
            raise ApiError(404, "not_found", f"No open lifecycle for netuid {netuid}")
        body = _subnet(row) if row is not None else {"netuid": netuid}
        if lifecycle is not None:
            body["lifecycle_id"] = lifecycle.id
            body["registered_at_block"] = lifecycle.registered_at_block
            body["ended_block"] = lifecycle.ended_block
        if include == "history":
            body["history"] = []
        return body

    @app.get("/rankings")
    def rankings(
        session: Session = Depends(db),
        by: str = "spot_price",
        market_kind: str = "alpha_amm",
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        if by not in {"spot_price", "tao_reserve", "user_net_flow", "trade_volume"}:
            raise ApiError(400, "invalid_argument", f"unknown ranking {by}")
        query = select(Subnet)
        if market_kind != "root":
            query = query.where(Subnet.market_kind == "alpha_amm")
        rows = session.scalars(query).all()
        incomplete = 0
        items = []
        for row in rows:
            if by == "user_net_flow":
                flow = session.scalars(
                    select(CapitalFlow).where(CapitalFlow.lifecycle_id == row.lifecycle_id)
                ).first()
                if flow is None or flow.relative_strength is None:
                    incomplete += 1
                    continue
            items.append(_subnet(row))
        return {"by": by, "items": items, "coverage": {"incomplete": incomplete}}

    @app.get("/prices")
    def prices(
        session: Session = Depends(db),
        lifecycle_id: int | None = None,
        quote: str | None = None,
        limit: int = Depends(limit_of),
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        query = select(AlphaPriceHistory)
        if lifecycle_id is not None:
            query = query.where(AlphaPriceHistory.lifecycle_id == lifecycle_id)
        found = session.scalars(query.limit(limit)).all()
        return {
            "items": [
                {
                    "price_kind": "spot",
                    "block_number": price.block_number,
                    "lifecycle_id": price.lifecycle_id,
                    "price_rao_per_alpha": rao(price.price_rao_per_alpha),
                    "spec_version": None
                    if session.get(Block, price.block_number) is None
                    else session.get(Block, price.block_number).spec_version,
                    "quote": quote,
                }
                for price in found
            ]
        }

    @app.get("/candles")
    def candles(
        session: Session = Depends(db),
        basis: str = Query(...),
        interval: str = Query(...),
        lifecycle_id: int | None = None,
        limit: int = Depends(limit_of),
        cursor: str | None = None,
        sort: str | None = None,
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        sort_of("candles", sort)
        if basis not in {"spot_state", "executed_trade"}:
            raise ApiError(400, "invalid_argument", "basis must be spot_state or executed_trade")
        query = select(MarketCandle).where(MarketCandle.candle_basis == basis, MarketCandle.interval == interval)
        if lifecycle_id is not None:
            query = query.where(MarketCandle.lifecycle_id == lifecycle_id)
        if cursor:
            stamp = datetime.fromisoformat(str(decode_cursor(cursor)))
            query = query.where(MarketCandle.bucket_start < stamp)
        rows = session.scalars(query.order_by(MarketCandle.bucket_start.desc()).limit(limit + 1)).all()
        items, extra = _trim(rows, limit)
        return {
            "basis": basis,
            "items": [_candle(row) for row in items],
            "next_cursor": None if extra is None else encode_cursor(extra.bucket_start.isoformat()),
        }

    @app.get("/volume")
    def volume(
        session: Session = Depends(db),
        lifecycle_id: int = Query(...),
        interval: str = Query(...),
        include: str | None = None,
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        rows = session.scalars(
            select(MarketCandle).where(
                MarketCandle.lifecycle_id == lifecycle_id,
                MarketCandle.interval == interval,
                MarketCandle.candle_basis == "executed_trade",
            )
        ).all()
        body = {
            "lifecycle_id": lifecycle_id,
            "interval": interval,
            "buy_tao_rao": rao(sum((row.buy_tao_rao or 0) for row in rows)),
            "sell_tao_rao": rao(sum((row.sell_tao_rao or 0) for row in rows)),
            "total_tao_rao": rao(sum((row.buy_tao_rao or 0) + (row.sell_tao_rao or 0) for row in rows)),
        }
        if include == "counter":
            body["chain_counter"] = {
                "volume_counter_delta": rao(sum((row.volume_counter_delta or 0) for row in rows))
            }
        return body

    @app.get("/reserves")
    def reserves(
        session: Session = Depends(db),
        lifecycle_id: int | None = None,
        limit: int = Depends(limit_of),
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        query = select(SubnetPoolSnapshot)
        if lifecycle_id is not None:
            query = query.where(SubnetPoolSnapshot.lifecycle_id == lifecycle_id)
        rows = session.scalars(query.order_by(SubnetPoolSnapshot.block_number.desc()).limit(limit)).all()
        return {
            "items": [
                {
                    "block_number": row.block_number,
                    "lifecycle_id": row.lifecycle_id,
                    "tao_reserve_rao": rao(row.tao_reserve_rao),
                    "alpha_reserve_rao": rao(row.alpha_reserve_rao),
                }
                for row in rows
            ]
        }

    @app.get("/flows")
    def flows(
        session: Session = Depends(db),
        lifecycle_id: int | None = None,
        interval: str | None = None,
        limit: int = Depends(limit_of),
        sort: str | None = None,
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        sort_of("flows", sort)
        query = select(CapitalFlow)
        if lifecycle_id is not None:
            query = query.where(CapitalFlow.lifecycle_id == lifecycle_id)
        if interval is not None:
            query = query.where(CapitalFlow.interval == interval)
        rows = session.scalars(query.order_by(CapitalFlow.bucket_start.desc()).limit(limit)).all()
        return {
            "items": [
                {
                    "lifecycle_id": row.lifecycle_id,
                    "interval": row.interval,
                    "bucket_start": utc(row.bucket_start),
                    "user_net_tao_rao": rao(row.user_net_tao_rao),
                    "protocol_residual_tao_rao": rao(row.protocol_residual_tao_rao),
                    "emission_tao_in_rao": rao(row.emission_tao_in_rao),
                    "formula_version": row.formula_version,
                }
                for row in rows
            ]
        }

    @app.get("/whales")
    def whales(
        session: Session = Depends(db),
        severity: str | None = None,
        threshold_name: str | None = None,
        limit: int = Depends(limit_of),
        sort: str | None = None,
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        sort_of("whales", sort)
        query = select(WhaleEvent)
        if severity is not None:
            query = query.where(WhaleEvent.severity == severity)
        if threshold_name is not None:
            query = query.where(WhaleEvent.threshold_name == threshold_name)
        rows = session.scalars(query.limit(limit)).all()
        return {
            "items": [
                {
                    "event_type": row.event_type,
                    "wallet": row.wallet,
                    "severity": row.severity,
                    "threshold_name": row.threshold_name,
                    "value_tao_rao": rao(row.value_tao_rao),
                }
                for row in rows
            ]
        }

    @app.get("/wallets/{ss58}")
    def wallet(ss58: str, session: Session = Depends(db), consistent: bool = True) -> dict:
        require_checkpoint(session, consistent)
        transfers = session.scalars(
            select(WalletTransaction).where(
                (WalletTransaction.from_ss58 == ss58) | (WalletTransaction.to_ss58 == ss58)
            )
        ).all()
        balance = session.scalars(
            select(WalletBalanceSnapshot).where(WalletBalanceSnapshot.ss58 == ss58).order_by(WalletBalanceSnapshot.block_number.desc())
        ).first()
        positions = session.scalars(select(WalletStakePosition).where(WalletStakePosition.coldkey == ss58)).all()
        return {
            "ss58": ss58,
            "coverage": "watched",
            "transfers": [
                {"amount_rao": rao(row.amount_rao), "transfer_kind": row.transfer_kind} for row in transfers
            ],
            "balance": None if balance is None else {"free_tao_rao": rao(balance.free_tao_rao), "source": balance.source},
            "positions": [{"stake_rao": rao(row.stake_rao)} for row in positions],
        }

    @app.get("/anomalies")
    def anomalies(
        session: Session = Depends(db),
        detector: str | None = None,
        severity: str | None = None,
        status: str | None = None,
        sort: str | None = None,
        limit: int = Depends(limit_of),
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        sort_of("anomalies", sort)
        query = select(MarketAnomaly)
        if detector is not None:
            query = query.where(MarketAnomaly.detector == detector)
        if severity is not None:
            query = query.where(MarketAnomaly.severity == severity)
        if status is not None:
            query = query.where(MarketAnomaly.status == status)
        rows = session.scalars(query.limit(limit)).all()
        return {
            "description": RESEARCH,
            "items": [
                {
                    "detector": row.detector,
                    "method": row.method,
                    "observed_value": ratio(row.observed_value),
                    "threshold": ratio(row.threshold),
                    "severity": row.severity,
                    "status": row.status,
                }
                for row in rows
            ],
        }

    @app.get("/indicators")
    def indicators(
        session: Session = Depends(db),
        indicator: str = Query(...),
        parameter_set: str = Query(...),
        lifecycle_id: int | None = None,
        limit: int = Depends(limit_of),
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        query = select(TechnicalIndicator).where(
            TechnicalIndicator.indicator == indicator,
            TechnicalIndicator.parameter_set == parameter_set,
        )
        if lifecycle_id is not None:
            query = query.where(TechnicalIndicator.lifecycle_id == lifecycle_id)
        rows = session.scalars(query.limit(limit)).all()
        return {
            "items": [
                {
                    "indicator": row.indicator,
                    "parameter_set": row.parameter_set,
                    "value": ratio(row.value),
                    "inputs_ready": row.inputs_ready,
                }
                for row in rows
            ]
        }

    @app.get("/features")
    def features(
        session: Session = Depends(db),
        lifecycle_id: int = Query(...),
        interval: str = Query(...),
        feature_version: str = Query(...),
        as_of: int = Query(...),
        consistent: bool = True,
    ) -> dict:
        require_checkpoint(session, consistent)
        rows = session.scalars(
            select(TradingFeature).where(
                TradingFeature.lifecycle_id == lifecycle_id,
                TradingFeature.interval == interval,
                TradingFeature.feature_version == feature_version,
                TradingFeature.as_of_block == as_of,
            )
        ).all()
        return {
            "as_of": as_of,
            "items": [
                {
                    "as_of_block": row.as_of_block,
                    "feature_version": row.feature_version,
                    "close_rao": rao(row.close_rao),
                    "sma": ratio(row.sma),
                    "vwap": ratio(row.vwap),
                }
                for row in rows
            ],
        }

    @app.get("/coverage")
    def coverage_route(session: Session = Depends(db), consistent: bool = True) -> dict:
        require_checkpoint(session, consistent)
        low, high, count = session.connection().exec_driver_sql(
            "SELECT min(block_number), max(block_number), count(*) FROM btis.blocks"
        ).one()
        unsupported = session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.issue_code == "runtime_unsupported")
        )
        return {
            "datasets": [
                {
                    "dataset": "blocks",
                    "minimum_block": low,
                    "maximum_block": high,
                    "row_count": int(count),
                    "missing_count": None,
                    "unsupported_count": int(unsupported or 0),
                    "provider": "archive",
                }
            ]
        }

    @app.get("/quality")
    def quality(session: Session = Depends(db), consistent: bool = True) -> dict:
        require_checkpoint(session, consistent)
        reports = session.scalars(select(DataQualityReport).order_by(DataQualityReport.created_at.desc()).limit(20)).all()
        counts = session.connection().exec_driver_sql(
            "SELECT issue_code, count(*) FROM btis.data_quality_issues "
            "WHERE status = 'quarantined' GROUP BY issue_code"
        ).all()
        return {
            "reports": [{"id": row.id, "unsupported_count": row.unsupported_count} for row in reports],
            "open_issues": {code: int(count) for code, count in counts},
        }

    return app


def _trim(rows: list, limit: int) -> tuple[list, object | None]:
    if len(rows) <= limit:
        return rows, None
    return rows[:limit], rows[limit - 1]


def _subnet(row: Subnet | None) -> dict:
    if row is None:
        return {}
    return {
        "netuid": row.netuid,
        "lifecycle_id": row.lifecycle_id,
        "name": row.name,
        "market_kind": row.market_kind,
        "spot_price_rao": rao(row.spot_price_rao),
        "tao_reserve_rao": rao(row.tao_reserve_rao),
        "as_of_block": row.as_of_block,
    }


def _candle(row: MarketCandle) -> dict:
    body = {
        "basis": row.candle_basis,
        "interval": row.interval,
        "bucket_start": utc(row.bucket_start),
        "lifecycle_id": row.lifecycle_id,
        "open_price_rao": rao(row.open_price_rao),
        "high_price_rao": rao(row.high_price_rao),
        "low_price_rao": rao(row.low_price_rao),
        "close_price_rao": rao(row.close_price_rao),
    }
    if row.candle_basis == "executed_trade":
        body["buy_tao_rao"] = rao(row.buy_tao_rao)
        body["sell_tao_rao"] = rao(row.sell_tao_rao)
        body["vwap_numerator_rao"] = rao(row.vwap_numerator_rao)
        body["vwap_denominator_rao"] = rao(row.vwap_denominator_rao)
    return body
