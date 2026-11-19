import json
import logging

from app.core.logging import JsonFormatter
from app.core.redaction import redact


def test_redacts_url_userinfo_and_bearer_tokens() -> None:
    text = (
        "connect postgresql://btis_writer:secret@127.0.0.1/btis "
        "wss://ops:hunter2@entrypoint.example:443 "
        "Authorization: Bearer abc.def "
        "api_key=supersecret"
    )
    hidden = redact(text)
    assert "secret@" not in hidden
    assert "hunter2" not in hidden
    assert "abc.def" not in hidden
    assert "supersecret" not in hidden
    assert "btis_writer:***@" in hidden
    assert "Authorization: Bearer ***" in hidden


def test_json_formatter_redacts_the_message() -> None:
    formatter = JsonFormatter("live")
    record = logging.LogRecord(
        name="btis.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="dsn postgresql://user:pw@localhost/btis",
        args=(),
        exc_info=None,
    )
    payload = json.loads(formatter.format(record))
    assert payload["process"] == "live"
    assert payload["level"] == "INFO"
    assert "pw@" not in payload["message"]
    assert "user:***@" in payload["message"]
