"""Read-only X access. The live poster is refused from tests.

xAI runs x_search on its own servers. This module never sends a post, like, follow, or direct message.
"""

from __future__ import annotations

import json
from urllib import request

from app.application.outside_signal_collect import x_recent_search_url, x_search_body
from app.config.settings import OutsideSignalSettings


class LiveTransport:
    """Production HTTP. Tests must not construct this and then send."""

    def post(self, url: str, headers: dict[str, str], body: dict) -> dict:
        return _send(url, headers, body, method="POST")

    def get(self, url: str, headers: dict[str, str]) -> dict:
        return _send(url, headers, None, method="GET")


def _send(url: str, headers: dict[str, str], body: dict | None, *, method: str) -> dict:
    data = None if body is None else json.dumps(body).encode()
    outgoing = request.Request(url, data=data, headers=headers, method=method)
    with request.urlopen(outgoing, timeout=30) as response:  # noqa: S310
        return json.loads(response.read().decode())


def xai_request(settings: OutsideSignalSettings, *, now) -> dict:
    """The body tests inspect. The bearer header is added only by the live call."""
    return {
        "url": "https://api.x.ai/v1/responses",
        "body": x_search_body(settings, now=now),
    }


def x_request(handle: str) -> dict:
    return {"url": x_recent_search_url(handle), "method": "GET"}


def reader_for(transport) -> object:
    if isinstance(transport, LiveTransport):
        raise RuntimeError("refusing a live X read from the test path")
    return transport
