"""Shared page shell and cell formatting for the read-only research pages."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from decimal import Decimal, localcontext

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

PRIMARY_NAV = (
    ("/", "Home"),
    ("/setup", "Setup"),
    ("/btss", "Signals"),
    ("/btps", "Paper trading"),
    ("/btbs", "Backtests"),
)
MORE_NAV = (
    ("Markets", (("/desk", "Desk"), ("/dashboard", "Analytics"))),
    ("Health", (("/environment", "Pipeline"), ("/readiness", "System checks"))),
    ("Research", (("/research", "Research screen"), ("/btss/learning", "Learning"), ("/btss/compare", "Compare"), ("/btrs", "Risk"), ("/btes", "Dry run"))),
)
USER_NAV = (("/btss/settings", "Strategy settings"),)

STYLE = """
:root{
  --fg:#111;--muted:#6b6b6b;--line:#ececec;--bg:#f6f6f6;--card:#fff;--accent:#111;
  --accent-soft:#f3f3f3;--ink:#111;--ink-muted:#8a8a8a;--ok:#0f9f6e;--warn:#b45309;--bad:#e11d48;--info:#6b6b6b;
  --shadow:none;--radius:10px;--teal:#14b8a6
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--fg);font:13px/1.45 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.skip{position:absolute;left:-999px;top:0}
.skip:focus{left:1rem;top:1rem;z-index:6;background:#fff;padding:.4rem .7rem;border-radius:8px}
.shell{min-height:100vh}
.ticker{display:flex;gap:1.4rem;align-items:center;height:32px;padding:0 1.25rem;background:#fff;border-bottom:1px solid var(--line);font-size:12px;color:var(--muted);overflow:auto;white-space:nowrap}
.ticker b{color:var(--fg);font-variant-numeric:tabular-nums}
.chrome{position:sticky;top:0;z-index:5;background:#fff}
.site{position:static;display:flex;align-items:center;gap:.85rem;height:52px;padding:0 1.1rem;background:#fff;border-bottom:1px solid var(--line)}
.brand{display:flex;gap:.55rem;align-items:center;color:var(--fg);text-decoration:none;flex:none}
.mark{width:1.55rem;height:1.55rem;border-radius:7px;display:grid;place-items:center;background:var(--teal);color:#fff;font-weight:700;font-size:10px;letter-spacing:-.04em}
.brand strong{display:block;font-size:15px;letter-spacing:-.03em}
.brand small{display:block;color:var(--muted);font-size:11px;margin-top:-2px}
.nav-toggle{position:absolute;width:1px;height:1px;opacity:0}
.nav-button{display:none;margin-left:auto;border:1px solid var(--line);border-radius:999px;padding:.35rem .7rem;font-weight:650;cursor:pointer}
nav{display:flex;align-items:center;gap:.15rem;min-width:0;flex:1}
nav a.tab,nav summary,.user summary{display:inline-flex;align-items:center;color:#3f3f3f;text-decoration:none;border-radius:999px;padding:.4rem .75rem;font-size:14px;font-weight:600;letter-spacing:0;white-space:nowrap;cursor:pointer}
nav a.tab:hover,nav summary:hover,.user summary:hover{background:#f3f3f3;color:#111}
nav a.tab.active,nav summary.active,.user summary.active{background:#111;color:#fff}
nav details, .user{position:relative}
nav summary, .user summary{list-style:none}
nav summary::-webkit-details-marker,.user summary::-webkit-details-marker{display:none}
.panel{position:absolute;top:calc(100% + .35rem);left:0;z-index:8;min-width:14rem;background:#fff;border:1px solid var(--line);border-radius:12px;padding:.35rem;box-shadow:0 10px 30px rgba(17,17,17,.08)}
.user{margin-left:auto;flex:none}
.user .panel{right:0;left:auto}
.panel p{margin:.55rem .7rem .15rem;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.panel a{display:block;color:#111;text-decoration:none;border-radius:8px;padding:.45rem .7rem;font-size:14px;font-weight:600}
.panel a:hover,.panel a.active{background:#f3f3f3}
.panel a.active{background:#111;color:#fff}
.workspace{max-width:1440px;margin:0 auto;padding:0 1.25rem 2.5rem}
.topbar{display:flex;justify-content:space-between;align-items:flex-end;gap:1rem;padding:1.35rem 0 .15rem}
.topbar h1{margin:0;font-size:1.35rem;font-weight:650;line-height:1.15;letter-spacing:-.03em}
main{padding:1rem 0 0}
h2{font-size:.95rem;margin:0 0 .7rem;letter-spacing:-.02em}
h3{font-size:11px;margin:1rem 0 .45rem;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
section{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:none;padding:.15rem 0 .2rem;margin-bottom:.7rem;overflow:auto}
section>h2,section>.note,section>.sysgrid,section>p,section>form,section>ul,section>details,section>.cards,section>.summary,section>.grid,section>.sparks,section>.board,section>.chips{padding-left:1rem;padding-right:1rem}
section>h2{padding-top:.85rem}
section:not(:has(table, form, .state, .scroll, ul, svg, .summary, .cards)):has(> p.muted){display:flex;align-items:baseline;gap:.8rem;padding:.65rem 1rem;margin-bottom:.4rem;box-shadow:none}
section:not(:has(table, form, .state, .scroll, ul, svg, .summary, .cards)):has(> p.muted) h2{margin:0;font-size:.95rem}
section:not(:has(table, form, .state, .scroll, ul, svg, .summary, .cards)):has(> p.muted) p{margin:0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:1rem}
.grid section{margin-bottom:0}
form.filters{display:flex;flex-wrap:wrap;gap:.85rem;align-items:flex-end;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);padding:.9rem 1rem;margin-bottom:1rem}
form.filters label,form.auth label,form.settings label{display:flex;flex-direction:column;font-size:12px;font-weight:600;color:var(--muted);gap:.3rem}
form.settings{display:grid;gap:1rem;max-width:42rem}
form.settings.wide{max-width:none}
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
.chart{width:100%;height:auto;display:block;margin:0 0 .7rem;background:transparent;border:0}
button{font:inherit;font-weight:650;padding:.45rem .9rem;border:0;border-radius:999px;background:#111;color:#fff;cursor:pointer}
button:hover{background:#333}
td form{margin:0}
td button{background:#fff;color:#111;border:1px solid var(--line);padding:.22rem .55rem;border-radius:999px}
table{border-collapse:collapse;width:100%;min-width:720px;font-variant-numeric:tabular-nums}
th{text-align:left;font-weight:650;font-size:10px;color:#8a8a8a;letter-spacing:.06em;text-transform:uppercase;border-bottom:1px solid var(--line);padding:.45rem .75rem;white-space:nowrap;position:sticky;top:0;background:#fafafa}
td{border-bottom:1px solid #f2f2f2;padding:.42rem .75rem;vertical-align:middle}
td.num,th.num{text-align:right;white-space:nowrap}
tr:last-child td{border-bottom:0}
tbody tr:hover td{background:#f7f9fc}
.scroll{max-height:28rem;overflow:auto;border:1px solid var(--line);border-radius:12px}
.scroll table{margin:0}
.muted{color:var(--muted)}
time,.badge{white-space:nowrap}
.steps{list-style:none;margin:0;padding:0 1rem 1rem;display:grid;gap:.55rem}
.steps li{display:flex;gap:.7rem;align-items:flex-start}
.steps .n{flex:none;width:1.45rem;height:1.45rem;border-radius:999px;display:grid;place-items:center;background:#111;color:#fff;font-size:11px;font-weight:700}
.steps .n.done{background:var(--ok)}
.steps .n.next{background:var(--warn)}
.steps p{margin:.15rem 0 0}
.blockers{margin:.2rem 1rem .8rem;padding:0;list-style:none}
.blockers li{margin:.7rem 0}
.blockers p{margin:.2rem 0 0}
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
.summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:.65rem}
.summary .stat{border:1px solid var(--line);border-radius:10px;padding:.7rem .85rem}
.sysgrid{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:.45rem;padding-bottom:.9rem}
.sys{display:flex;flex-direction:column;gap:.1rem;min-width:0;border:1px solid var(--line);border-radius:8px;padding:.55rem .6rem .5rem;text-decoration:none;color:inherit;background:#fff}
.sys b{font-size:1.05rem;font-weight:650;font-variant-numeric:tabular-nums;letter-spacing:-.03em}
.sys span{font-size:10px;letter-spacing:.08em;color:var(--muted)}
.sys i{display:block;height:3px;margin-top:.4rem;border-radius:99px;background:#e7e7e7;position:relative}
.sys i::after{content:"";position:absolute;inset:0 auto 0 0;width:var(--w);border-radius:99px;background:#111}
.sys.ok i::after{background:var(--ok)}
.sys.warn i::after{background:var(--warn)}
.sys.bad i::after{background:var(--bad)}
.summary .stat b{display:block;font-size:1.35rem;font-weight:650;letter-spacing:-.03em}
.summary .stat>span{font-size:11px;color:var(--muted);letter-spacing:.03em;text-transform:uppercase}
.board{margin:1.15rem 0 .2rem}
.board>h3{margin:0 0 .45rem}
.sparks{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:.65rem}
.spark{border:1px solid var(--line);border-radius:12px;padding:.7rem .85rem .2rem;min-width:0;background:#fff}
.spark header{display:flex;justify-content:space-between;align-items:baseline;gap:.75rem}
.spark header b{font-size:.92rem;font-weight:650;letter-spacing:-.02em;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.spark header span{font-variant-numeric:tabular-nums;font-weight:650;white-space:nowrap}
.spark .meta{margin:.1rem 0 .45rem;color:var(--muted);font-size:12px}
.spark .chart{height:64px;margin:0}
.spark>.muted{margin:.15rem 0 .55rem}
main details summary{cursor:pointer;color:var(--accent);margin-top:.7rem;font-weight:650}
ul.plain{list-style:none;padding:0;margin:0}
ul.plain li{padding:.5rem 0;border-bottom:1px solid var(--line)}
ul.plain li:last-child{border-bottom:0}
.chips a{display:inline-block;margin:0 .45rem .45rem 0;padding:.28rem .7rem;border:1px solid var(--line);border-radius:999px;text-decoration:none;color:var(--fg);background:#fff}
.chips a.active,.chips a:hover{border-color:#111;color:#fff;background:#111}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:.85rem}
.cards a{display:flex;flex-direction:column;gap:.35rem;min-height:7.5rem;background:#fff;border:1px solid var(--line);border-radius:12px;padding:1rem 1.05rem;text-decoration:none;color:var(--fg)}
.cards a:hover{border-color:var(--accent);background:#fff}
.cards b{font-size:1.02rem;letter-spacing:-.02em}
.cards p{margin:0;color:var(--muted);font-size:13px}
.site-foot{color:var(--muted);font-size:12px;padding:1.25rem 0 0}
@media(max-width:800px){
  .site{height:auto;flex-wrap:wrap;padding:.55rem .75rem;gap:.35rem}
  .brand small{display:none}
  .nav-button{display:inline-flex}
  nav{display:none;order:4;flex-basis:100%;flex-direction:column;align-items:stretch;padding:.2rem 0 .4rem}
  .nav-toggle:checked ~ nav{display:flex}
  nav a.tab{border-radius:10px}
  .panel{position:static;box-shadow:none;min-width:0}
  .user{order:2}
  .workspace{padding-left:.75rem;padding-right:.75rem}
  .topbar{align-items:flex-start;flex-direction:column}
  .sysgrid{grid-template-columns:repeat(2,minmax(0,1fr))}
}
"""


def _nav_link(href: str, name: str, active: str, *, tab: bool = False) -> str:
    mark = " active" if href == active else ""
    kind = "tab" if tab else ""
    classes = " ".join(part for part in (kind, mark.strip()) if part)
    class_attr = f' class="{classes}"' if classes else ""
    return f'<a{class_attr} href="{href}">{html.escape(name)}</a>'


def _more_menu(active: str) -> str:
    advanced = {href for _label, items in MORE_NAV for href, _name in items}
    summary = f'<summary class="{"active" if active in advanced else ""}">More</summary>'
    groups = []
    for label, items in MORE_NAV:
        links = "".join(_nav_link(href, name, active) for href, name in items)
        groups.append(f"<p>{html.escape(label)}</p>{links}")
    return f'<details class="more">{summary}<div class="panel">{"".join(groups)}</div></details>'


def _user_menu(active: str) -> str:
    principal = CURRENT.get()
    if principal is None:
        return ""
    items = list(USER_NAV)
    if principal.is_admin:
        items.append(("/admin", "Admin"))
    links = "".join(_nav_link(href, name, active) for href, name in items)
    links += '<a href="/logout">Sign out</a>'
    chosen = {href for href, _name in items}
    summary = f'<summary class="{"active" if active in chosen else ""}">{html.escape(principal.username)}</summary>'
    return f'<details class="user">{summary}<div class="panel">{links}</div></details>'


def page(title: str, body: str, *, active: str, refresh: int | None = None, ticker: str = "") -> str:
    tabs = "".join(_nav_link(href, name, active, tab=True) for href, name in PRIMARY_NAV)
    refresh_tag = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="color-scheme" content="light">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"{refresh_tag}"
        f"<title>{html.escape(title)}</title>"
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">'
        f"<style>{STYLE}</style></head><body>"
        '<a class="skip" href="#content">Skip to content</a><div class="shell"><div class="chrome">'
        f"{ticker}"
        '<header class="site"><a class="brand" href="/"><span class="mark">BT</span><span><strong>BTIS</strong>'
        "<small>Research</small></span></a>"
        '<input id="nav-toggle" class="nav-toggle" type="checkbox">'
        '<label class="nav-button" for="nav-toggle">Menu</label>'
        f"<nav>{tabs}{_more_menu(active)}</nav>{_user_menu(active)}</header></div><div class=\"workspace\">"
        f'<header class="topbar"><h1>{html.escape(title)}</h1></header>'
        f'<main id="content">{body}</main>'
        f'<p class="site-foot">{html.escape(RESEARCH_LABEL)}</p></div></div></body></html>'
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


def tao_amount(rao: Decimal | int) -> Decimal:
    """Convert rao for display without rounding a NUMERIC(78, 0) balance."""
    value = Decimal(rao)
    with localcontext() as context:
        context.prec = max(context.prec, len(value.as_tuple().digits))
        return value / RAO_PER_TAO


def tao(rao: Decimal | int | None, *, missing: str = "withheld") -> str:
    """Exact TAO text for a rao amount. The rao integer stays in the tooltip."""
    if rao is None:
        return f'<span class="muted">{html.escape(missing)}</span>'
    amount = tao_amount(rao)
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


TAOSTATS_UP = "#14b8a6"
TAOSTATS_DOWN = "#ef4444"


def series_svg(points: list[Decimal | None], *, color: str = "") -> str:
    """A line through observed points. A missing point breaks the line and is not drawn as zero.

    The stroke matches the Taostats sparkline: teal when the last observation is at least
    the first, red when it is lower. ``color`` is accepted so existing callers keep working.
    """
    del color
    usable = [point for point in points if point is not None]
    if len(usable) < 2:
        return ""
    low = min(usable)
    high = max(usable)
    span = high - low or Decimal(1)
    stroke = TAOSTATS_DOWN if usable[-1] < usable[0] else TAOSTATS_UP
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
        f'<path d="{path}" fill="none" stroke="{stroke}" stroke-width="1.75" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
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
        tone = TAOSTATS_UP if close_price >= open_price else TAOSTATS_DOWN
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
        for value, tone, shift in ((buy, TAOSTATS_UP, 0.0), (sell, TAOSTATS_DOWN, bar)):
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
