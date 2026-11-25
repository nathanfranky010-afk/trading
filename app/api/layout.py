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
    "no_runs": "No stored runs",
    "no_decisions": "No stored decisions",
    "no_accounts": "No paper account",
    "no_orders": "No dry-run order",
    "insufficient_data": "Insufficient stored history",
    "failed": "Simulation failed",
    "completed_no_trades": "Completed with no fills",
}

NAV_GROUPS = (
    ("Overview", (("/", "Home"), ("/readiness", "Readiness"))),
    ("Markets", (("/dashboard", "Analytics"), ("/btss", "Signals"))),
    ("Research", (("/btbs", "Simulations"), ("/btrs", "Risk"), ("/btps", "Paper"), ("/btes", "Dry run"))),
)

STYLE = """
:root{
  --fg:#172033;--muted:#5d6880;--line:#e4e8f0;--bg:#f3f5f8;--card:#fff;--accent:#1d4ed8;
  --accent-soft:#e8efff;--ink:#10141c;--ink-muted:#b7c0d0;--ok:#157347;--warn:#9a6700;--bad:#b42318;--info:#4b5568;
  --shadow:0 1px 2px rgba(16,24,40,.05),0 8px 24px rgba(16,24,40,.04);
  --radius:14px
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 "Segoe UI",ui-sans-serif,system-ui,-apple-system,sans-serif}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.skip{position:absolute;left:-999px;top:0}
.skip:focus{left:1rem;top:1rem;z-index:5;background:#fff;padding:.4rem .7rem;border-radius:8px}
.shell{display:grid;grid-template-columns:248px minmax(0,1fr);min-height:100vh}
aside{position:sticky;top:0;height:100vh;overflow:auto;background:var(--ink);color:#e8edf5;padding:1.15rem .85rem 1.3rem;display:flex;flex-direction:column;gap:1.25rem}
.brand{display:flex;gap:.7rem;align-items:center;color:inherit;text-decoration:none;padding:0 .35rem}
.mark{width:2.1rem;height:2.1rem;border-radius:10px;display:grid;place-items:center;background:#1d4ed8;color:#fff;font-weight:700;letter-spacing:-.04em}
.brand strong{display:block;font-size:15px;letter-spacing:-.02em}
.brand small{display:block;color:var(--ink-muted);font-size:12px}
nav{display:flex;flex-direction:column;gap:.85rem}
.nav-label{margin:0 0 .3rem;padding:0 .65rem;color:#8b97ab;font-size:11px;font-weight:650;letter-spacing:.08em;text-transform:uppercase}
nav a{display:block;color:#d5dce8;text-decoration:none;border-radius:10px;padding:.42rem .65rem;font-size:14px}
nav a:hover{background:rgba(255,255,255,.06);color:#fff}
nav a.active{background:#1d4ed8;color:#fff}
.aside-foot{margin-top:auto;color:var(--ink-muted);font-size:12px;line-height:1.4;padding:.2rem .4rem}
.workspace{min-width:0}
.topbar{display:flex;justify-content:space-between;align-items:flex-end;gap:1rem;padding:1.35rem 1.75rem 0}
.topbar h1{margin:0;font-size:1.7rem;line-height:1.15;letter-spacing:-.035em}
.account{color:var(--muted);font-size:13px;white-space:nowrap}
.account a{color:var(--accent);text-decoration:none;font-weight:600}
main{padding:1.1rem 1.75rem 3rem}
h2{font-size:1rem;margin:0 0 .7rem;letter-spacing:-.02em}
h3{font-size:12px;margin:1rem 0 .45rem;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
section{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);padding:1.05rem 1.15rem 1.15rem;margin-bottom:1rem}
section:not(:has(table, form, .state, .scroll, ul, svg, .summary, .cards)):has(> p.muted){display:flex;align-items:baseline;gap:.8rem;padding:.65rem 1rem;margin-bottom:.4rem;box-shadow:none}
section:not(:has(table, form, .state, .scroll, ul, svg, .summary, .cards)):has(> p.muted) h2{margin:0;font-size:.95rem}
section:not(:has(table, form, .state, .scroll, ul, svg, .summary, .cards)):has(> p.muted) p{margin:0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:1rem}
.grid section{margin-bottom:0}
form.filters{display:flex;flex-wrap:wrap;gap:.85rem;align-items:flex-end;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);padding:.9rem 1rem;margin-bottom:1rem}
form.filters label,form.auth label,form.settings label{display:flex;flex-direction:column;font-size:12px;font-weight:600;color:var(--muted);gap:.3rem}
form.settings{display:grid;gap:1rem;max-width:42rem}
form.settings fieldset{border:1px solid var(--line);border-radius:12px;margin:0;padding:.9rem 1rem 1rem}
form.settings legend{font-weight:700;padding:0 .25rem}
.field-help{font-weight:400;color:var(--muted);font-size:13px;line-height:1.45}
form.settings ul{margin:.2rem 0 0;padding-left:1.1rem}
form.settings li{margin:.45rem 0}
select,input{font:inherit;padding:.48rem .6rem;border:1px solid #d5dbe6;border-radius:10px;background:#fff;color:var(--fg)}
select[name=lifecycle_id]{min-width:16rem}
form.auth{display:grid;gap:.85rem;width:min(420px,100%);background:var(--card);border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow);padding:1.25rem}
form.auth button{width:100%}
.workspace:has(form.auth) .topbar{justify-content:center}
.workspace:has(form.auth) .topbar h1{width:min(420px,100%)}
.workspace:has(form.auth) main{display:flex;flex-direction:column;align-items:center;padding-top:6vh}
.workspace:has(form.auth) .note{width:min(420px,100%)}
.chart{width:100%;height:auto;display:block;margin:0 0 .7rem;background:#fbfcfe;border:1px solid var(--line);border-radius:12px}
button{font:inherit;font-weight:650;padding:.5rem 1rem;border:0;border-radius:10px;background:var(--accent);color:#fff;cursor:pointer}
button:hover{background:#1e40af}
td form{margin:0}
td button{background:#fff;color:var(--accent);border:1px solid var(--line);padding:.28rem .6rem}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{text-align:left;font-weight:650;font-size:12px;color:var(--muted);letter-spacing:.02em;border-bottom:1px solid var(--line);padding:.55rem .6rem;white-space:nowrap;position:sticky;top:0;background:#fbfcfe}
td{border-bottom:1px solid var(--line);padding:.55rem .6rem;vertical-align:top}
td.num,th.num{text-align:right;white-space:nowrap}
tr:last-child td{border-bottom:0}
tbody tr:hover td{background:#f7f9fc}
.scroll{max-height:28rem;overflow:auto;border:1px solid var(--line);border-radius:12px}
.scroll table{margin:0}
.muted{color:var(--muted)}
time,.badge{white-space:nowrap}
.note{color:var(--muted);font-size:13px;margin:.15rem 0 .75rem}
.badge{display:inline-block;padding:.08rem .5rem;border-radius:999px;font-size:12px;font-weight:650;background:#eef1f6;color:var(--info)}
.badge.ok{background:#e5f6ec;color:var(--ok)}
.badge.warn{background:#fdf3d7;color:var(--warn)}
.badge.bad{background:#fde8e6;color:var(--bad)}
.state{border:1px solid var(--line);border-left:4px solid var(--info);background:#f8fafc;padding:.75rem .9rem;border-radius:12px}
.state.warn{border-left-color:var(--warn);background:#fffaf0}
.state.bad{border-left-color:var(--bad);background:#fff6f5}
.state strong{display:block}
.state code{font-size:12px;color:var(--muted)}
.state p{margin:.25rem 0 0}
.summary{display:flex;flex-wrap:wrap;gap:1.25rem;align-items:center}
.summary .stat b{display:block;font-size:1.25rem;letter-spacing:-.03em}
.summary .stat>span{font-size:12px;color:var(--muted)}
details summary{cursor:pointer;color:var(--accent);margin-top:.7rem;font-weight:650}
ul.plain{list-style:none;padding:0;margin:0}
ul.plain li{padding:.5rem 0;border-bottom:1px solid var(--line)}
ul.plain li:last-child{border-bottom:0}
.chips a{display:inline-block;margin:0 .45rem .45rem 0;padding:.28rem .7rem;border:1px solid var(--line);border-radius:999px;text-decoration:none;color:var(--fg);background:#fff}
.chips a.active,.chips a:hover{border-color:var(--accent);color:var(--accent);background:var(--accent-soft)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:.85rem}
.cards a{display:flex;flex-direction:column;gap:.35rem;min-height:7.5rem;background:#fbfcfe;border:1px solid var(--line);border-radius:12px;padding:1rem 1.05rem;text-decoration:none;color:var(--fg)}
.cards a:hover{border-color:#b9c9f5;background:#fff;box-shadow:var(--shadow)}
.cards b{font-size:1.02rem;letter-spacing:-.02em}
.cards p{margin:0;color:var(--muted);font-size:13px}
@media(max-width:960px){
  .shell{grid-template-columns:1fr}
  aside{position:sticky;top:0;height:auto;z-index:4;padding:.75rem}
  .brand small,.aside-foot,.nav-label{display:none}
  nav{flex-direction:row;flex-wrap:nowrap;gap:.75rem;overflow-x:auto}
  nav>div{display:flex;gap:.35rem}
  nav a{display:inline-block;white-space:nowrap}
  .topbar,main{padding-left:1rem;padding-right:1rem}
  .topbar{align-items:flex-start;flex-direction:column}
}
"""


def page(title: str, body: str, *, active: str, refresh: int | None = None) -> str:
    principal = CURRENT.get()
    signed_in = principal is not None and principal.via != "disabled"
    groups = list(NAV_GROUPS)
    if signed_in and principal.is_admin:
        groups.append(("Admin", (("/admin", "Admin"),)))
    links = "".join(
        '<div><p class="nav-label">'
        + html.escape(label)
        + "</p>"
        + "".join(
            f'<a href="{href}"{_cls("active", href == active)}>{html.escape(name)}</a>' for href, name in items
        )
        + "</div>"
        for label, items in groups
    )
    account = (
        f'<div class="account">{html.escape(principal.username)} · {html.escape(principal.role)} · '
        '<a href="/logout">Sign out</a></div>'
        if signed_in
        else ""
    )
    refresh_tag = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="color-scheme" content="light">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"{refresh_tag}"
        f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>"
        '<a class="skip" href="#content">Skip to content</a><div class="shell"><aside>'
        '<a class="brand" href="/"><span class="mark">BT</span><span><strong>BTIS</strong>'
        "<small>Research console</small></span></a>"
        f"<nav>{links}</nav>"
        f'<p class="aside-foot">{html.escape(RESEARCH_LABEL)}</p></aside><div class="workspace">'
        f'<header class="topbar"><h1>{html.escape(title)}</h1>{account}</header>'
        f'<main id="content">{body}</main></div></div></body></html>'
    )


def state_block(status: int, code: str, message: str) -> str:
    tone = "bad" if code in {"processing_failed", "unsupported_runtime", "invalid_argument", "failed"} else "warn"
    if code in {"method_not_configured", "not_found", "no_runs", "no_decisions", "no_accounts", "no_orders"}:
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


def tao(rao: Decimal | int | None, *, missing: str = "withheld") -> str:
    """Exact TAO text for a rao amount. The rao integer stays in the tooltip."""
    if rao is None:
        return f'<span class="muted">{html.escape(missing)}</span>'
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


def series_svg(points: list[Decimal | None], *, color: str = "var(--accent)") -> str:
    """A line through observed points. A missing point breaks the line and is not drawn as zero."""
    usable = [point for point in points if point is not None]
    if len(usable) < 2:
        return ""
    low = min(usable)
    high = max(usable)
    span = high - low or Decimal(1)
    width, height, pad = 720, 140, 8
    last = len(points) - 1
    commands: list[str] = []
    pen_down = False
    for index, point in enumerate(points):
        if point is None:
            pen_down = False
            continue
        x = pad + (width - 2 * pad) * index / last
        y = pad + (height - 2 * pad) * (1 - float((point - low) / span))
        commands.append(f"{'L' if pen_down else 'M'}{x:.1f},{y:.1f}")
        pen_down = True
    path = " ".join(commands)
    return (
        f'<svg class="chart" viewBox="0 0 {width} {height}" role="img">'
        f'<path d="{path}" fill="none" stroke="{color}" stroke-width="1.5"/>'
        "</svg>"
    )


def candle_svg(bars: list[tuple[Decimal, Decimal, Decimal, Decimal]]) -> str:
    """OHLC bars from stored spot prices. An empty list draws nothing."""
    if not bars:
        return ""
    prices = [float(price) for bar in bars for price in bar]
    low = min(prices)
    high = max(prices)
    span = high - low or 1.0
    width, height, pad = 720, 160, 8
    slot = (width - 2 * pad) / len(bars)
    body = max(slot * 0.55, 1.0)

    def y(price: Decimal) -> float:
        return pad + (height - 2 * pad) * (1 - (float(price) - low) / span)

    parts = []
    for index, (open_price, high_price, low_price, close_price) in enumerate(bars):
        center = pad + slot * index + slot / 2
        tone = "var(--ok)" if close_price >= open_price else "var(--bad)"
        parts.append(
            f'<line x1="{center:.1f}" y1="{y(high_price):.1f}" x2="{center:.1f}" y2="{y(low_price):.1f}" stroke="{tone}" stroke-width="1"/>'
        )
        top = min(y(open_price), y(close_price))
        rect_height = max(abs(y(close_price) - y(open_price)), 1.0)
        parts.append(
            f'<rect x="{(center - body / 2):.1f}" y="{top:.1f}" width="{body:.1f}" height="{rect_height:.1f}" fill="{tone}"/>'
        )
    return f'<svg class="chart" viewBox="0 0 {width} {height}" role="img">{"".join(parts)}</svg>'


def volume_svg(buys: list[Decimal | None], sells: list[Decimal | None]) -> str:
    """Buy and sell volume. A missing bucket is a gap, and a stored zero is a zero-height bar."""
    if not buys and not sells:
        return ""
    observed = [float(value) for value in [*buys, *sells] if value is not None]
    if not observed:
        return ""
    peak = max(observed) or 1.0
    count = max(len(buys), len(sells))
    width, height, pad = 720, 140, 8
    slot = (width - 2 * pad) / count
    bar = slot * 0.35
    parts = []
    for index in range(count):
        buy = buys[index] if index < len(buys) else None
        sell = sells[index] if index < len(sells) else None
        x = pad + slot * index
        for value, tone, shift in ((buy, "var(--ok)", 0.0), (sell, "var(--bad)", bar)):
            if value is None:
                continue
            bar_height = (height - 2 * pad) * (float(value) / peak)
            parts.append(
                f'<rect x="{x + shift:.1f}" y="{height - pad - bar_height:.1f}" '
                f'width="{bar:.1f}" height="{bar_height:.1f}" fill="{tone}"/>'
            )
    return f'<svg class="chart" viewBox="0 0 {width} {height}" role="img">{"".join(parts)}</svg>'


def short(value: str | None, keep: int = 6) -> str:
    if value is None:
        return withheld()
    if len(value) <= keep * 2 + 1:
        return html.escape(value)
    return f'<span title="{html.escape(value)}">{html.escape(value[:keep])}…{html.escape(value[-keep:])}</span>'
