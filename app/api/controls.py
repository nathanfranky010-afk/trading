"""One row per research control family. The test checks each marker is still in that file."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Control:
    file: str
    route: str
    label: str
    marker: str
    reads: str
    mutates: str


CONTROLS = (
    Control("app/api/layout.py", "/", "Skip", "Skip to content", "nothing", "nothing"),
    Control("app/api/layout.py", "/", "Wordmark", ">BTIS<", "nothing", "nothing"),
    Control("app/api/layout.py", "/logout", "Sign out", "Sign out", "session cookie", "clears the session"),
    Control("app/api/home.py", "/", "Home cards", '"/readiness"', "checkpoints", "nothing"),
    Control("app/api/dashboard.py", "/dashboard", "Window", 'name="window"', "stored candles and flows", "nothing"),
    Control("app/api/dashboard.py", "/dashboard", "Minimum reserve", 'name="min_tao_reserve"', "pool reserve", "nothing"),
    Control("app/api/dashboard.py", "/dashboard", "Rank by", 'name="sort"', "scores", "nothing"),
    Control("app/api/dashboard.py", "/dashboard", "Refresh", 'name="refresh"', "nothing", "nothing"),
    Control("app/api/dashboard.py", "/dashboard", "Lifecycle", 'name="lifecycle_id"', "open lifecycles", "nothing"),
    Control("app/api/dashboard.py", "/dashboard", "Apply", ">Apply<", "the selected filters", "nothing"),
    Control("app/api/dashboard.py", "/dashboard", "Subnet trace", "Signals for this lifecycle", "lifecycle and netuid", "nothing"),
    Control("app/api/btss_page.py", "/btss", "Action", '_select("action"', "stored signals", "nothing"),
    Control("app/api/btss_page.py", "/btss", "Validation", ">Validation ", "signal status", "nothing"),
    Control("app/api/btss_page.py", "/btss", "Next", "Next page", "the filter cursor", "nothing"),
    Control("app/api/btbs_page.py", "/btbs", "Compare", "Compare selected", "stored runs", "nothing"),
    Control("app/api/btrs_page.py", "/btrs", "Verdict", "verdict=", "stored decisions", "nothing"),
    Control("app/api/btes_page.py", "/btes", "Order", "order=", "dry-run orders", "nothing"),
    Control("app/api/btps_page.py", "/btps", "Save paper settings", "Save paper settings", "paper account", "account and worker, execution stays false"),
    Control("app/api/btps_page.py", "/paper/review", "Approve version", "Approve version", "strategy version", "one review row"),
    Control("app/api/readiness.py", "/readiness", "Readiness", "Readiness is computed from stored rows", "checkpoints", "nothing"),
    Control("app/api/auth_web.py", "/login", "Sign in", "Sign in", "username and password", "session cookie"),
    Control("app/api/auth_web.py", "/admin/tokens", "Create token", "Create token", "users", "stores a token hash"),
    Control("app/api/auth_web.py", "/admin/tokens", "Revoke", ">Revoke<", "token row", "sets revoked_at"),
)
