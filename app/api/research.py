"""ASGI app for the research pages (Analytics, Signals, Simulations, Research).

Live pages read BTIS_LIVE_READ_DATABASE_URL, else BTIS_TEST_DATABASE_URL, else BTIS_DATABASE_URL.
Simulations stay on BTIS_RESEARCH_DATABASE_URL, else BTIS_TEST_DATABASE_URL. Sign-in is always on.
A database named btis is refused for the live read.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.auth.service import Authenticator
from app.config.loader import live_read_database_url, load_config, paper_database_url, research_database_url
from app.core.errors import ConfigError
from app.paper.worker import require_test_database
from app.workers.service import is_service, preflight

settings = load_config(require_database=False)
live_url = require_test_database(live_read_database_url())
historical_url = research_database_url()
if is_service():
    preflight(settings, service=True, urls=(live_url, historical_url))
live_engine = create_engine(live_url, poolclass=NullPool)
historical_engine = live_engine if historical_url == live_url else create_engine(historical_url, poolclass=NullPool)
paper_factory = None
paper_error = None
try:
    paper_url = require_test_database(paper_database_url())
except ConfigError as exc:
    paper_url = ""
    paper_error = str(exc)
if paper_url and paper_url != historical_url:
    paper_engine = live_engine if paper_url == live_url else create_engine(paper_url, poolclass=NullPool)
    paper_factory = sessionmaker(bind=paper_engine)
app = create_app(
    sessionmaker(bind=live_engine),
    auth=Authenticator.from_settings(settings),
    paper_factory=paper_factory,
    paper_error=paper_error,
    research_factory=sessionmaker(bind=historical_engine),
)
