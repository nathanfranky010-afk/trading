from pathlib import Path

from app.config.loader import project_root

FORBIDDEN = (
    "submit_shielded",
    "submit_call",
    "submit_signature",
    "submit_signed",
    "prepare_call",
    ".execute(",
    "bittensor.intents",
)


def test_application_code_does_not_submit_transactions() -> None:
    root = project_root() / "app"
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(root)
        for token in FORBIDDEN:
            if token in text:
                offenders.append(f"{relative} contains {token}")
        if "import bittensor" in text and not str(relative).startswith("blockchain/"):
            offenders.append(f"{relative} imports bittensor outside the chain adapter")
    assert offenders == []


def test_package_imports() -> None:
    import app
    from app.core.errors import BtisError, ConfigError

    assert app.__version__ == "0.1.0"
    assert issubclass(ConfigError, BtisError)
