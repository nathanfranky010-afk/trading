"""Provider-agnostic model client. Tests use a fake. The key is never stored here."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Protocol

from app.config.settings import ResearchAgentSettings

INSTRUCTION = (
    "Explain the pinned shortlist from tool results. Do not predict prices, "
    "give a buy or sell instruction, or claim a cause. Numbers come from tools."
)


@dataclass(frozen=True)
class ModelTurn:
    kind: str
    text: str = ""
    tool: str | None = None
    arguments: dict | None = None
    tokens: int = 0


class ModelClient(Protocol):
    def complete(self, messages: tuple[dict, ...], tools: tuple[str, ...]) -> ModelTurn:
        """One turn. Implementations used in tests must not open a socket."""


@dataclass
class FakeModel:
    turns: list[ModelTurn]
    calls: int = 0
    seen: list | None = None

    def complete(self, messages: tuple[dict, ...], tools: tuple[str, ...]) -> ModelTurn:
        self.calls += 1
        if self.seen is not None:
            self.seen.append(messages)
        if not self.turns:
            return ModelTurn("report", "done")
        return self.turns.pop(0)


@dataclass(frozen=True)
class DisabledModel:
    reason: str

    def complete(self, messages: tuple[dict, ...], tools: tuple[str, ...]) -> ModelTurn:
        raise RuntimeError(self.reason)


def instruction_hash() -> str:
    return hashlib.sha256(INSTRUCTION.encode()).hexdigest()


def fingerprint(settings: ResearchAgentSettings) -> dict[str, str]:
    return {
        "api_style": settings.api_style,
        "base_url_host": settings.base_url.split("/")[2],
        "config_version": settings.config_version,
        "instruction_hash": instruction_hash(),
        "model": settings.model,
        "provider": settings.provider,
        "temperature": str(settings.temperature),
    }


def identity_changed(previous: dict[str, str], current: dict[str, str]) -> bool:
    """Temperature alone does not stale a hard evaluation. A model or provider change does."""
    keys = ("provider", "base_url_host", "model", "api_style", "instruction_hash", "config_version")
    return any(previous.get(key) != current.get(key) for key in keys)


def apply_model_change(
    settings: ResearchAgentSettings,
    changes: dict,
    *,
    actor: str,
    at: str,
) -> tuple[ResearchAgentSettings, dict]:
    """Change non-secret fields. The audit row has fingerprints, never a key."""
    old = fingerprint(settings)
    data = settings.model_dump()
    for key, value in changes.items():
        if key in {"api_key", "BTIS_XAI_API_KEY", "XAI_API_KEY"}:
            raise ValueError("the API key is not a setting")
        if key not in data:
            raise ValueError(f"unknown setting {key}")
        data[key] = value
    updated = ResearchAgentSettings.model_validate(data)
    new = fingerprint(updated)
    audit = {
        "actor": actor,
        "at": at,
        "evaluation_stale": identity_changed(old, new),
        "new_fingerprint": new,
        "old_fingerprint": old,
        "execution_enabled": False,
    }
    return updated, audit


def key_present(environ: dict[str, str]) -> bool:
    return bool(environ.get("BTIS_XAI_API_KEY", "").strip() or environ.get("XAI_API_KEY", "").strip())


def client_for(settings: ResearchAgentSettings, environ: dict[str, str], transport=None) -> ModelClient:
    """The live transport is used only when enabled, a key is present, and a transport is supplied.

    Passing no transport returns a disabled client. Tests supply a fake model directly.
    """
    if not settings.enabled:
        return DisabledModel("disabled")
    if not key_present(environ):
        return DisabledModel("missing_api_key")
    if transport is None:
        return DisabledModel("missing_api_key")
    from app.infrastructure.xai_client import LiveTransport, XaiResponsesClient

    if isinstance(transport, LiveTransport):
        raise RuntimeError("refusing a live xAI transport from client_for; construct XaiResponsesClient only outside tests")
    return XaiResponsesClient(settings, transport)
