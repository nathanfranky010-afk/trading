"""ASGI app for the research pages (Analytics, Signals, Simulations).

The database is BTIS_RESEARCH_DATABASE_URL, else BTIS_TEST_DATABASE_URL. Sign-in is always on.
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.api.app import create_app
from app.auth.service import Authenticator
from app.config.loader import load_config, paper_database_url, research_database_url
from app.core.errors import ConfigError
from app.paper.worker import require_test_database
from app.workers.service import is_service, preflight

settings = load_config(require_database=False)
database_url = research_database_url()
if is_service():
    preflight(settings, service=True, urls=(database_url,))
engine = create_engine(database_url, poolclass=NullPool)
paper_factory = None
paper_error = None
try:
    live_url = require_test_database(paper_database_url())
except ConfigError as exc:
    live_url = ""
    paper_error = str(exc)
if live_url and live_url != database_url:
    paper_engine = create_engine(live_url, poolclass=NullPool)
    paper_factory = sessionmaker(bind=paper_engine)
app = create_app(
    sessionmaker(bind=engine),
    auth=Authenticator.from_settings(settings),
    paper_factory=paper_factory,
    paper_error=paper_error,
)
