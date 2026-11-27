"""Text scan for chain submission.

SQLAlchemy session and connection calls are database reads and writes.
Fully qualified SwapRuntimeApi quote names are read-only. Neither is a
signed submission. This module and the certification scanner may quote
the banned tokens; a call next to that quote is still a hit.
"""

from __future__ import annotations

import io
import re
import tokenize

SQL_EXECUTE = re.compile(r"(?<![\w])(?:session|connection|conn)\.execute\(")
QUOTE_APIS = (
    "SwapRuntimeApi.sim_swap_tao_for_alpha",
    "SwapRuntimeApi.sim_swap_alpha_for_tao",
)
SCANNERS = frozenset({"backtesting/certification.py", "core/submission_scan.py"})
SCANNER_NEEDLES = (
    "submit_shielded",
    "submit_call",
    "submit_signature",
    "submit_signed",
    "sign_and_submit",
    "author_submit",
    "prepare_call",
    "bittensor.intents",
    ".execute(",
    "import bittensor",
    "from bittensor",
    "sim_swap",
    "submit_",
    "Keypair",
    "execution_enabled=True",
    "execution_enabled = True",
)
SCANNER_PHRASES = (
    "signing scan clear; paper and execution do not import bittensor or submit",
    'names sim_swap"',
    'contains submit_"',
)


def chain_execute(code: str) -> bool:
    """True when a dotted execute call is not a SQLAlchemy session or connection call."""
    return ".execute(" in SQL_EXECUTE.sub("", code)


def names_swap_quote(code: str, filename: str) -> bool:
    """True when a line names a swap quote outside the read-only API.

    ``market.py`` is the quote client. A fully qualified SwapRuntimeApi
    quote string is the read-set name, not a submit.
    """
    if filename == "market.py":
        return False
    reduced = code
    for api in QUOTE_APIS:
        reduced = reduced.replace(api, "")
    return "sim_swap" in reduced


def prepare_source(text: str, relative: str) -> str:
    """Drop database executes, and drop the signing scanner's own quoted needles."""
    reduced = SQL_EXECUTE.sub("", text)
    if relative.replace("\\", "/") in SCANNERS:
        for needle in SCANNER_NEEDLES:
            reduced = reduced.replace(f'"{needle}"', '""')
            reduced = reduced.replace(f"'{needle}'", "''")
        for phrase in SCANNER_PHRASES:
            reduced = reduced.replace(phrase, "")
    return reduced


def fee_divisor_literal(text: str) -> bool:
    """True when ``65535`` is a numeric literal, not a comment or docstring."""
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
    except tokenize.TokenError:
        return "65535" in text
    return any(token.type == tokenize.NUMBER and token.string == "65535" for token in tokens)
