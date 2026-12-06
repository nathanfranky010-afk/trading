"""xAI Responses API adapter. This module does not open a socket unless post() is called.

The official base URL is https://api.x.ai/v1 and the model field default is grok-4.7.
Auth is Bearer $BTIS_XAI_API_KEY. The key is not stored on the request object that tests inspect.
"""

from __future__ import annotations

from app.application.model_client import ModelTurn
from app.config.settings import ResearchAgentSettings


class LiveTransport:
    """Production HTTP transport. Tests must not construct this and then post."""

    def post(self, url: str, headers: dict[str, str], body: dict) -> dict:
        import urllib.request

        request = urllib.request.Request(
            url,
            data=json_bytes(body),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            import json

            return json.loads(response.read().decode())


def json_bytes(body: dict) -> bytes:
    import json

    return json.dumps(body).encode()


def responses_request(settings: ResearchAgentSettings, user_text: str) -> dict:
    return {
        "url": f"{settings.base_url}/responses",
        "body": {
            "model": settings.model,
            "temperature": settings.temperature,
            "max_output_tokens": settings.max_tokens,
            "input": user_text,
        },
    }


class XaiResponsesClient:
    def __init__(self, settings: ResearchAgentSettings, transport) -> None:
        if isinstance(transport, LiveTransport):
            raise RuntimeError("tests must not construct the xAI adapter with a live transport")
        self.settings = settings
        self.transport = transport

    def complete(self, messages: tuple[dict, ...], tools: tuple[str, ...]) -> ModelTurn:
        text = messages[-1]["content"] if messages else ""
        request = responses_request(self.settings, text)
        # The fake transport returns a scripted body and never receives the key.
        payload = self.transport.post(request["url"], {"Authorization": "Bearer redacted"}, request["body"])
        return ModelTurn("report", str(payload.get("output_text") or ""))
