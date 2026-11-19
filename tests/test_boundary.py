from pathlib import Path

from app.config.loader import project_root

FORBIDDEN = (
    "submit_shielded",
    "submit_call",
    "submit_signature",
    "submit_signed",
    "import bittensor",
    ".execute(",
)


def test_application_code_does_not_submit_transactions() -> None:
    root = project_root() / "app"
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            if token in text:
                offenders.append(f"{path.relative_to(root)} contains {token}")
    assert offenders == []


def test_package_imports() -> None:
    import app
    from app.core.errors import BtisError, ConfigError

    assert app.__version__ == "0.1.0"
    assert issubclass(ConfigError, BtisError)
