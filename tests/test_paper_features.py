"""Stored spots produce the repository return and volatility. A gap stays missing."""

import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.analytics.correlation import REGIME_VERSION, ReturnPoint
from app.config.loader import environment_value, project_root
from app.database.models import Block, CollectionCheckpoint, MarketRegime, SubnetLifecycle, SubnetPoolSnapshot
from app.paper.features import observed_drawdown, paired_pearson, regime_label, spot_features

WHEN = datetime(2026, 11, 25, 17, 0, tzinfo=timezone.utc)
BLOCK = 9_640_100
TAO = 1_000_000_000


def _url() -> str:
    url = os.environ.get("BTIS_TEST_DATABASE_URL", "") or environment_value("BTIS_TEST_DATABASE_URL") or ""
    if not url:
        pytest.skip("BTIS_TEST_DATABASE_URL is not set")
    if not str(make_url(url).database or "").endswith("_test"):
        pytest.fail("database name must end with _test")
    return url


def test_hand_calculated_spots_match_and_a_later_price_is_invisible() -> None:
    url = _url()
    cfg = Config(str(project_root() / "alembic.ini"))
    cfg.set_main_option("script_location", str(project_root() / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            session = Session(bind=connection)
            before = session.scalar(
                select(func.count()).select_from(CollectionCheckpoint).where(CollectionCheckpoint.stream == "live_blocks")
            )
            lifecycle, other, broken, gapped = _lifecycles(session)
            _spots(session, lifecycle, ((0, 100, 1_000 * TAO), (1, 110, None), (2, 99, 50 * TAO), (3, 500, None)))
            _spots(session, other, ((0, 200, None), (1, 220, None), (2, 198, None)))
            _spots(session, broken, ((0, 100, None), (1, None, 7 * TAO), (2, 110, None)))
            _spots(session, gapped, ((0, 100, None), (2, 110, None)))
            session.add(
                MarketRegime(
                    scope="subnet",
                    lifecycle_id=lifecycle.id,
                    as_of_block=BLOCK + 2,
                    model_version=REGIME_VERSION,
                    label="sideways",
                )
            )
            session.add(
                MarketRegime(
                    scope="subnet",
                    lifecycle_id=lifecycle.id,
                    as_of_block=BLOCK + 3,
                    model_version=REGIME_VERSION,
                    label="bullish",
                )
            )
            session.flush()
            view = spot_features(session, lifecycle.id, BLOCK + 2, equity_rao=80, peak_equity_rao=100)
            assert view.spot_rao == 99
            assert view.reserve_tao_rao == 50 * TAO
            assert view.returns == (Decimal("0.1"), Decimal("-0.1"))
            assert view.volatility == Decimal("0.02").sqrt()
            assert view.drawdown_rao == 20
            assert spot_features(session, lifecycle.id, BLOCK + 2, equity_rao=80, peak_equity_rao=100) == view
            assert regime_label(session, lifecycle.id, BLOCK + 2) == "sideways"
            assert regime_label(session, lifecycle.id, BLOCK + 1) is None
            later = spot_features(session, lifecycle.id, BLOCK + 3)
            assert later.spot_rao == 500
            assert spot_features(session, broken.id, BLOCK + 2).returns is None
            assert spot_features(session, gapped.id, BLOCK + 2).volatility is None
            assert observed_drawdown(None, 100) is None
            left = [ReturnPoint(BLOCK + 1, Decimal("0.1")), ReturnPoint(BLOCK + 2, Decimal("-0.1"))]
            right = [ReturnPoint(BLOCK + 1, Decimal("0.1")), ReturnPoint(BLOCK + 2, Decimal("-0.1"))]
            flat = [ReturnPoint(BLOCK + 1, Decimal(0)), ReturnPoint(BLOCK + 2, Decimal(0))]
            assert paired_pearson(left, right, BLOCK + 2, 2) == Decimal(1)
            assert paired_pearson(left, right, BLOCK + 2, 30) is None
            assert paired_pearson(left, flat, BLOCK + 2, 2) is None
            assert paired_pearson(left, right, BLOCK + 1, 2) is None
            assert session.scalar(
                select(func.count()).select_from(CollectionCheckpoint).where(CollectionCheckpoint.stream == "live_blocks")
            ) == before
            transaction.rollback()
    finally:
        engine.dispose()


def _lifecycles(session: Session) -> tuple[SubnetLifecycle, SubnetLifecycle, SubnetLifecycle, SubnetLifecycle]:
    rows = []
    for netuid in (9201, 9202, 9203, 9204):
        row = SubnetLifecycle(
            netuid=netuid,
            registered_at_block=BLOCK,
            mechanism=1,
            market_kind="alpha_amm",
            first_seen_block=BLOCK,
        )
        session.add(row)
        rows.append(row)
    session.flush()
    return rows[0], rows[1], rows[2], rows[3]


def _spots(session: Session, lifecycle: SubnetLifecycle, points: tuple[tuple[int, int | None, int | None], ...]) -> None:
    for offset, spot, reserve in points:
        number = BLOCK + offset
        if session.get(Block, number) is None:
            session.add(
                Block(
                    block_number=number,
                    block_hash=f"paper-feature-{offset}",
                    block_time=WHEN + timedelta(seconds=12 * offset),
                    spec_version=491,
                    source="backfill",
                )
            )
            session.flush()
        session.add(
            SubnetPoolSnapshot(
                block_number=number,
                lifecycle_id=lifecycle.id,
                tao_reserve_rao=reserve,
                alpha_reserve_rao=10,
                spot_price_rao=spot,
            )
        )
    session.flush()
