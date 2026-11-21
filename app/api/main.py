"""ASGI app for `btis-api`. The process reads `BTIS_DATABASE_URL_READER` and does not call the chain."""

from __future__ import annotations

from app.api.service import create_app
from app.auth.service import Authenticator
from app.config.loader import load_config
from app.workers.service import is_service, preflight

settings = load_config(require_database=False)
if is_service():
    preflight(settings, service=True, urls=(settings.database_url_reader,))
app = create_app(settings, auth=Authenticator.from_settings(settings))
