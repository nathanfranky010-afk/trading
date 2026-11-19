"""Read-only HTTP API. Requests do not call the chain."""

from app.api.service import bind_address, create_app

__all__ = ["bind_address", "create_app"]
