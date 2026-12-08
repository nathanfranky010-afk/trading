"""Write the research app OpenAPI document. No database, environment, or network.

    python -m app.api.dump_openapi
    python -m app.api.dump_openapi --check
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SNAPSHOT = Path(__file__).resolve().parents[2] / "desk" / "src" / "api" / "openapi.json"


def render() -> str:
    """Sorted JSON for `app.openapi()`. Importing this does not open a database."""
    from app.api.app import create_app

    app = create_app(lambda: None, auth=None, close_sessions=False)
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    text = render()
    document = json.loads(text)
    schemas = document["components"]["schemas"]
    pin = schemas["MarketPin"]["properties"]
    signal = schemas["SignalRow"]["properties"]
    factor = schemas["SignalFactorRow"]["properties"]
    if "score_version" not in pin or pin["score_version"]["type"] != "string":
        sys.stderr.write("MarketPin is missing score_version\n")
        return 1
    if "signal_id" not in signal or "action" not in signal or "additionalProperties" in signal:
        sys.stderr.write("SignalRow is not a typed object\n")
        return 1
    if schemas["SignalRow"].get("additionalProperties") is not False:
        sys.stderr.write("SignalRow still allows free-form fields\n")
        return 1
    if "name" not in factor or "value" not in factor:
        sys.stderr.write("SignalFactorRow is not a typed object\n")
        return 1
    if "--check" in args:
        current = SNAPSHOT.read_text(encoding="utf-8") if SNAPSHOT.is_file() else ""
        if current != text:
            sys.stderr.write("desk/src/api/openapi.json is stale. Run python -m app.api.dump_openapi\n")
            return 1
        return 0
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
