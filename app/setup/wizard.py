"""Beginner paper setup. Presets are suggestions. Arming and auto-validation stay off until confirmed."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR
from pathlib import Path

from app.core.errors import ConfigError

RAO = 1_000_000_000


@dataclass(frozen=True)
class Profile:
    key: str
    label: str
    opening_tao: Decimal
    order_size_tao: int
    risk_budget: Decimal
    stop_distance: Decimal
    run_id: str
    account_name: str


PROFILES = (
    Profile("beginner", "Beginner", Decimal("100"), 1, Decimal("0.01"), Decimal("0.05"), "beginner-paper", "paper"),
    Profile("small", "Small", Decimal("50"), 1, Decimal("0.01"), Decimal("0.05"), "small-paper", "paper"),
)


def profile_by_key(key: str) -> Profile:
    for item in PROFILES:
        if item.key == key:
            return item
    raise ConfigError("profile")


def max_buy_tao(opening_tao: Decimal, risk_budget: Decimal, stop_distance: Decimal) -> int:
    """floor(equity * r / d). The paper rule uses the same floor, in TAO for this check."""
    if opening_tao <= 0 or risk_budget <= 0 or stop_distance <= 0:
        raise ConfigError("amount must be positive")
    raw = (opening_tao * risk_budget / stop_distance).to_integral_value(rounding=ROUND_FLOOR)
    return int(raw)


def order_fits(opening_tao: Decimal, order_size_tao: int, risk_budget: Decimal, stop_distance: Decimal) -> str | None:
    """None when the largest buy is at least the order size. Otherwise a sentence the page can show."""
    largest = max_buy_tao(opening_tao, risk_budget, stop_distance)
    if largest < order_size_tao:
        return (
            f"The largest buy is {largest} TAO, which is smaller than the {order_size_tao} TAO order. "
            "Raise the opening TAO or choose a smaller order."
        )
    return None


def evidence_note(strategy: str, version: str, run_id: int | None, status: str | None, start: int | None, end: int | None) -> str:
    """A starting sentence the person edits. It is not a URL and it is not a live order."""
    if run_id is None:
        return f"I reviewed {strategy} version {version} and its stored signals. This note is not a live order."
    return (
        f"I looked at backtest {run_id} for {strategy} version {version}, "
        f"blocks {start} to {end}, status {status}. This note is not a live order."
    )


def write_paper_account(name: str, directory: Path) -> Path:
    """Write only the account name. The file is the one paper.sh reads when BTIS_PAPER_ACCOUNT is unset."""
    cleaned = name.strip()
    if not cleaned or any(mark in cleaned for mark in ("/", "\\", "\n", "://", " ")):
        raise ConfigError("account name")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "paper-account"
    path.write_text(cleaned + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def read_paper_account(directory: Path) -> str:
    path = directory / "paper-account"
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8").strip()
