from app.config.loader import project_root
from app.core.submission_scan import chain_execute, fee_divisor_literal, names_swap_quote, prepare_source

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
        relative = str(path.relative_to(root))
        prepared = prepare_source(text, relative)
        for token in FORBIDDEN:
            present = chain_execute(prepared) if token == ".execute(" else token in prepared
            if present:
                offenders.append(f"{relative} contains {token}")
        if "import bittensor" in prepared and not relative.startswith("blockchain/"):
            offenders.append(f"{relative} imports bittensor outside the chain adapter")
    assert offenders == []


def test_submission_scan_keeps_chain_calls_and_ignores_database_and_quotes() -> None:
    assert chain_execute("rows = session.execute(statement)") is False
    assert chain_execute("connection.execute(text('SELECT 1'))") is False
    assert chain_execute("conn.execute(statement)") is False
    assert chain_execute("substrate.execute(call)") is True
    assert chain_execute('note = "substrate.execute(call)"') is True
    assert names_swap_quote('    "SwapRuntimeApi.sim_swap_tao_for_alpha",', "adaptation.py") is False
    assert names_swap_quote('    "SwapRuntimeApi.sim_swap_alpha_for_tao",', "adaptation.py") is False
    assert names_swap_quote('runtime("SwapRuntimeApi", "sim_swap_tao_for_alpha", {})', "paper.py") is True
    assert names_swap_quote("sim_swap_tao_for_alpha()", "market.py") is False
    assert fee_divisor_literal('"""gross * fee_rate // 65535."""\nfee = 1\n') is False
    assert fee_divisor_literal("fee = gross * rate // 65535\n") is True
    prepared = prepare_source("rows = session.execute(q)\nsubstrate.execute(x)\n", "api/read.py")
    assert "session.execute(" not in prepared
    assert "substrate.execute(" in prepared
    scanner = prepare_source(
        '"submit_signed"\n"import bittensor"\nf"{path} names sim_swap"\nsubstrate.execute(x)\ncontains submit_extrinsic()\n',
        "backtesting/certification.py",
    )
    assert "submit_signed" not in scanner
    assert "import bittensor" not in scanner
    assert "sim_swap" not in scanner
    assert "substrate.execute(" in scanner
    assert "submit_extrinsic" in scanner


def test_package_imports() -> None:
    import app
    from app.core.errors import BtisError, ConfigError

    assert app.__version__ == "0.1.0"
    assert issubclass(ConfigError, BtisError)
