"""ASGI app for `btis-api`. The process reads `BTIS_DATABASE_URL_READER` and does not call the chain."""

from __future__ import annotations

from app.api.service import create_app
from app.config.loader import load_config

app = create_app(load_config(require_database=False))
