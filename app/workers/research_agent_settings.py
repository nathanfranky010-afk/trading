"""Show or change non-secret research-agent settings. The key is never printed."""

from __future__ import annotations

import json
import sys

from app.application.model_client import apply_model_change, fingerprint, key_present
from app.config.loader import environment_value, load_config
from app.config.settings import ResearchAgentSettings


def show(settings: ResearchAgentSettings, environ: dict[str, str]) -> dict:
    payload = fingerprint(settings)
    payload["enabled"] = str(settings.enabled).lower()
    payload["key_present"] = "yes" if key_present(environ) else "no"
    payload["execution_enabled"] = "false"
    return payload


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    settings = load_config(require_database=False).research_agent
    environ = {"BTIS_XAI_API_KEY": environment_value("BTIS_XAI_API_KEY") or "", "XAI_API_KEY": environment_value("XAI_API_KEY") or ""}
    if not args or args[0] == "show":
        print(json.dumps(show(settings, environ), sort_keys=True))
        return 0
    if args[0] == "set" and len(args) == 3:
        updated, audit = apply_model_change(settings, {args[1]: _cast(args[1], args[2])}, actor="cli", at="cli")
        print(json.dumps({"audit_stale": audit["evaluation_stale"], "model": updated.model, "key_present": show(updated, environ)["key_present"]}, sort_keys=True))
        return 0
    print("usage: python -m app.workers.research_agent_settings show|set FIELD VALUE")
    return 2


def _cast(field: str, value: str):
    if field in {"temperature"}:
        return float(value)
    if field in {"max_tokens", "max_calls_per_run", "timeout_seconds"}:
        return int(value)
    if field == "enabled":
        return value.lower() in {"1", "true", "yes"}
    return value


if __name__ == "__main__":
    raise SystemExit(main())
