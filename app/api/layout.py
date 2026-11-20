"""Shared page shell and cell formatting for the read-only research pages."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from decimal import Decimal

from app.auth.service import CURRENT

RESEARCH_LABEL = "Research signals. Not trading instructions."
RAO_PER_TAO = Decimal(1_000_000_000)

STATE_LABELS = {
    "not_ready": "Data not yet collected",
    "coverage_gap": "Data not yet collected",
    "insufficient_history": "Insufficient historical coverage",
    "unsupported_runtime": "Unsupported runtime",
    "processing_failed": "Analytics processing failure",
    "method_not_configured": "Method not configured",
    "invalid_argument": "Invalid filter",
    "not_found": "Not found",
}

NAV = (
    ("/", "Home"),
    ("/dashboard", "Analytics"),
    ("/btss", "Signals"),
    ("/btbs", "Simulations"),
)

STYLE = """
:root{--fg:#1d2433;--muted:#6b7385;--line:#e3e6ec;--bg:#f6f7f9;--card:#fff;--accent:#2457c5;
--ok:#1f7a4d;--warn:#9a6700;--bad:#b42318;--info:#4b5563}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
header{background:var(--card);border-bottom:1px solid var(--line);padding:.6rem 1.5rem;display:flex;gap:1.5rem;align-items:center;flex-wrap:wrap}
header .brand{font-weight:700}
header nav a{color:var(--muted);text-decoration:none;margin-right:1rem;padding:.2rem 0}
header nav a.active{color:var(--fg);border-bottom:2px solid var(--accent)}
header .label{margin-left:auto;color:var(--muted);font-size:12px}
header .label+.label{margin-left:1rem}
header .label a{color:var(--accent)}
main{max-width:1200px;margin:0 auto;padding:1.25rem 1.5rem 3rem}
h1{font-size:20px;margin:0 0 1rem}
h2{font-size:15px;margin:0 0 .6rem}
h3{font-size:13px;margin:1rem 0 .4rem;color:var(--muted);text-transform:uppercase;letter-spacing:.03em}
section{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:1rem 1.1rem;margin-bottom:1rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:1rem}
.grid section{margin-bottom:0}
form.filters{display:flex;flex-wrap:wrap;gap:.75rem;align-items:flex-end;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.75rem 1rem;margin-bottom:1rem}
form.filters label{display:flex;flex-direction:column;font-size:12px;color:var(--muted);gap:.2rem}
select,input{font:inherit;padding:.3rem .45rem;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--fg)}
select[name=lifecycle_id]{max-width:320px}
button{font:inherit;padding:.35rem .9rem;border:0;border-radius:6px;background:var(--accent);color:#fff;cursor:pointer}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{text-align:left;font-weight:600;font-size:12px;color:var(--muted);border-bottom:1px solid var(--line);padding:.35rem .5rem;white-space:nowrap}
td{border-bottom:1px solid var(--line);padding:.35rem .5rem;vertical-align:top}
td.num,th.num{text-align:right;white-space:nowrap}
tr:last-child td{border-bottom:0}
.scroll{max-height:420px;overflow:auto}
.muted{color:var(--muted)}
time,.badge{white-space:nowrap}
.note{color:var(--muted);font-size:12px;margin:.2rem 0 .6rem}
.badge{display:inline-block;padding:.05rem .45rem;border-radius:999px;font-size:12px;font-weight:600;background:#eef1f6;color:var(--info)}
.badge.ok{background:#e6f4ec;color:var(--ok)}
.badge.warn{background:#fdf3d7;color:var(--warn)}
.badge.bad{background:#fde8e6;color:var(--bad)}
.state{border-left:3px solid var(--info);background:#f8f9fb;padding:.5rem .75rem;border-radius:4px}
.state.warn{border-color:var(--warn)}
.state.bad{border-color:var(--bad)}
.state strong{display:block}
.state code{font-size:12px;color:var(--muted)}
.state p{margin:.2rem 0 0}
.summary{display:flex;flex-wrap:wrap;gap:1.5rem;align-items:center}
.summary .stat b{display:block;font-size:18px}
.summary .stat>span{font-size:12px;color:var(--muted)}
details summary{cursor:pointer;color:var(--accent);margin-top:.6rem}
ul.plain{list-style:none;padding:0;margin:0}
ul.plain li{padding:.35rem 0;border-bottom:1px solid var(--line)}
ul.plain li:last-child{border-bottom:0}
.chips a{display:inline-block;margin:0 .4rem .4rem 0;padding:.15rem .6rem;border:1px solid var(--line);border-radius:999px;text-decoration:none;color:var(--fg);background:#fff}
.chips a.active{border-color:var(--accent);color:var(--accent)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:1rem}
.cards a{display:block;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:1rem;text-decoration:none;color:var(--fg)}
.cards a:hover{border-color:var(--accent)}
.cards p{margin:.3rem 0 0;color:var(--muted)}
"""


def page(title: str, body: str, *, active: str) -> str:
    principal = CURRENT.get()
    signed_in = principal is not None and principal.via != "disabled"
    nav = NAV + ((("/admin", "Admin"),) if signed_in and principal.is_admin else ())
    links = "".join(
        f'<a href="{href}"{_cls("active", href == active)}>{html.escape(name)}</a>' for href, name in nav
    )
    account = (
        f'<span class="label">{html.escape(principal.username)} · {html.escape(principal.role)} · '
        '<a href="/logout">Sign out</a></span>'
        if signed_in
        else ""
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="color-scheme" content="light">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>"
        f'<header><span class="brand">Bittensor research</span><nav>{links}</nav>'
        f'<span class="label">{html.escape(RESEARCH_LABEL)}</span>{account}</header>'
        f"<main><h1>{html.escape(title)}</h1>{body}</main></body></html>"
    )


def state_block(status: int, code: str, message: str) -> str:
    tone = "bad" if code in {"processing_failed", "unsupported_runtime", "invalid_argument"} else "warn"
    if code in {"method_not_configured", "not_found"}:
        tone = ""
    label = STATE_LABELS.get(code, code)
    return (
        f'<div class="state {tone}" data-status="{status}"><strong>{html.escape(label)}</strong>'
        f"<code>{html.escape(code)}</code><p>{html.escape(message)}</p></div>"
    )


def section(title: str, body: str, note: str = "") -> str:
    hint = f'<p class="note">{html.escape(note)}</p>' if note else ""
    return f"<section><h2>{html.escape(title)}</h2>{hint}{body}</section>"


def table(headers: list[str], rows: list[list[str]], *, numeric: set[int] = frozenset(), scroll: bool = False) -> str:
    """Cells are pre-escaped HTML. Columns in `numeric` are right-aligned."""
    if not rows:
        return ""
    head = "".join(
        f"<th{_cls('num', index in numeric)}>{html.escape(name)}</th>" for index, name in enumerate(headers)
    )
    body = "".join(
        "<tr>" + "".join(f"<td{_cls('num', index in numeric)}>{cell}</td>" for index, cell in enumerate(row)) + "</tr>"
        for row in rows
    )
    markup = f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    return f'<div class="scroll">{markup}</div>' if scroll else markup


def _cls(name: str, on: bool) -> str:
    return f' class="{name}"' if on else ""


def withheld() -> str:
    return '<span class="muted">withheld</span>'


def tao(rao: Decimal | int | None) -> str:
    """Exact TAO text for a rao amount. The rao integer stays in the tooltip."""
    if rao is None:
        return withheld()
    amount = Decimal(rao) / RAO_PER_TAO
    text = f"{amount:,.9f}".rstrip("0").rstrip(".")
    return f'<span title="{html.escape(str(rao))} rao">{html.escape(text)}</span>'


def when(value: datetime | None) -> str:
    if value is None:
        return withheld()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    value = value.astimezone(timezone.utc)
    return f'<time datetime="{value.isoformat()}" title="{value.isoformat()}">{value:%Y-%m-%d %H:%M} UTC</time>'


def text(value: object) -> str:
    if value is None:
        return withheld()
    return html.escape(str(value))


def number(value: int | None) -> str:
    if value is None:
        return withheld()
    return f"{int(value):,}"


def decimal(value: Decimal | float | None, places: int = 2, *, signed: bool = True) -> str:
    """Rounded for reading; the stored value stays in the tooltip."""
    if value is None:
        return withheld()
    sign = "+" if signed else ""
    return f'<span title="{html.escape(str(value))}">{Decimal(str(value)):{sign},.{places}f}</span>'


def badge(value: str, tone: str = "") -> str:
    return f'<span class="badge {tone}">{html.escape(value)}</span>'


def short(value: str | None, keep: int = 6) -> str:
    if value is None:
        return withheld()
    if len(value) <= keep * 2 + 1:
        return html.escape(value)
    return f'<span title="{html.escape(value)}">{html.escape(value[:keep])}…{html.escape(value[-keep:])}</span>'
