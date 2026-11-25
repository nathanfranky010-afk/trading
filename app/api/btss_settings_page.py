"""Strategy settings pages. A saved configuration stays UNVALIDATED and execution stays off."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.btbs_read import list_runs
from app.api.btss_read import coverage
from app.database.models import Block
from app.api.layout import page, section, table
from app.core.errors import ConfigError
from app.database.models.btss import OptimizationExperiment, Strategy, StrategyReview
from app.strategy.learning import cancel_experiment, learning_report, start_experiment
from app.strategy.lineage import append_configuration, list_versions, select_configuration, selected_configuration
from app.strategy.publish import evaluate_saved
from app.strategy.schema import FLOW_WINDOWS, FUSION_FACTORS, catalog, definition, normalize
from app.backtesting.optimize import Axis

_NOTE = "Research settings. Not a trading instruction. execution_enabled stays false."


def render_library(session: Session) -> str:
    rows = []
    for item in catalog():
        versions = list_versions(session, item.name)
        chosen = selected_configuration(session, item.name)
        rows.append(
            [
                f'<a href="/btss/settings/{html.escape(item.name)}">{html.escape(item.name)}</a>',
                html.escape(item.version),
                str(len(versions)),
                "none" if chosen is None else html.escape(str(chosen.version_id)),
                "UNVALIDATED",
                "false",
            ]
        )
    body = (
        f'<p class="note">{html.escape(_NOTE)} A selected version is the one the strategy pass reads. '
        "Selection does not validate a strategy or authorize paper trading.</p>"
        + table(["Strategy", "Definition", "Versions", "Selected id", "Validation", "Execution"], rows)
        + '<p><a href="/btss/learning">Learning</a> · <a href="/btss/compare">Comparison</a></p>'
    )
    return page("Strategy settings", section("Library", body), active="/btss/settings")


def render_settings(
    session: Session,
    name: str,
    *,
    error: str | None = None,
    notice: str | None = None,
    preview: str | None = None,
) -> str:
    item = definition(name)
    strategy = session.get(Strategy, name)
    versions = list_versions(session, name)
    chosen = selected_configuration(session, name)
    stored = None if not versions else selected_configuration(session, name) or _latest_stored(session, versions[-1].id)
    values = {} if stored is None else stored.normalized.parameters
    parts = [f'<p class="note">{html.escape(_NOTE)}</p>']
    if error:
        parts.append(f'<p class="note">{html.escape(error)}</p>')
    if notice:
        parts.append(f'<p class="note">{html.escape(notice)}</p>')
    if preview:
        parts.append(f'<p class="note">Canonical JSON</p><pre>{html.escape(preview)}</pre>')
    parts.append(_form(name, item, values, None if stored is None else stored.hypothesis, None if stored is None else stored.origin))
    parts.append(_fixed(item))
    parts.append(_context(item))
    parts.append(_history(name, versions, chosen))
    parts.append(_reviews(session, [row.id for row in versions]))
    parts.append(_range_form(versions))
    status = "UNVALIDATED" if strategy is None else strategy.validation_status
    parts.append(
        "<p class=\"note\">Strategy validation is "
        f"{html.escape(status)}. This page cannot mark it VALIDATED.</p>"
    )
    return page(f"Settings · {name}", "".join(parts), active="/btss/settings")


def apply_settings_post(session: Session, name: str, form: dict[str, str]) -> tuple[int, str]:
    action = form.get("action") or "save"
    if action == "select":
        select_configuration(session, name, _integer("version_id", form.get("version_id")), datetime.now(timezone.utc))
        return 200, render_settings(session, name, notice="Selected for research. Validation stays UNVALIDATED.")
    if action == "range":
        start = _integer("start_block", form.get("start_block"))
        end = _integer("end_block", form.get("end_block"))
        if end < start:
            raise ConfigError("range")
        observed = coverage(session)
        reasons = [
            label
            for label, block in (
                ("no_analytics_candles", observed["candle_block"]),
                ("no_analytics_flows", observed["flow_block"]),
                ("no_analytics_whales", observed["whale_block"]),
            )
            if block is None
        ]
        present = session.scalar(select(func.count()).select_from(Block).where(Block.block_number >= start, Block.block_number <= end))
        if int(present or 0) != end - start + 1:
            reasons.append("gap")
        if reasons:
            return 200, render_settings(
                session,
                name,
                notice="Research run was not started: " + ", ".join(reasons) + ". The strategy checkpoint was not moved.",
            )
        result = evaluate_saved(
            session,
            _integer("version_id", form.get("version_id")),
            start,
            end,
            datetime.now(timezone.utc),
        )
        notice = f"Research run status {result.status}. Stored signals {result.stored}. The strategy checkpoint was not moved."
        return 200, render_settings(session, name, notice=notice)
    if form.get("reviewed") != "yes":
        return 400, render_settings(session, name, error="Review the values before saving.")
    item = definition(name)
    parameters = _parameters(item, form)
    hypothesis = form.get("hypothesis") or ""
    origin = form.get("origin") or ""
    if action == "check":
        normalized = normalize(name, parameters)
        return 200, render_settings(session, name, notice="Checked. Nothing was saved.", preview=normalized.canonical)
    version = append_configuration(
        session,
        name,
        parameters,
        hypothesis=hypothesis,
        origin=origin,
        saved_at=datetime.now(timezone.utc),
    )
    return 200, render_settings(
        session,
        name,
        notice=f"Saved version {version.version}. It stays UNVALIDATED until a person selects it for research.",
    )


def render_learning(session: Session, *, error: str | None = None, notice: str | None = None) -> str:
    report = learning_report(session)
    experiments = list(session.scalars(select(OptimizationExperiment).order_by(OptimizationExperiment.id.desc()).limit(20)))
    lines = [
        f'<p class="note">{html.escape(_NOTE)} The fit is refused. Objective coefficients stay unset.</p>',
        f"<p class=\"note\">Ready: false. Fit refused: {html.escape(str(report['fit_refused']))}. "
        f"Message: {html.escape(str(report['fit_message']))}.</p>",
        f"<p class=\"note\">Gate names: {html.escape(', '.join(report['gate_names']))}. "
        "observed_span_208_blocks is an unmeasured constant, not a computed sample size.</p>",
        "<p class=\"note\">"
        f"Spot price observed: {html.escape(str(report['spot_price_observed']))}. "
        f"Trading feature observed: {html.escape(str(report['trading_feature_observed']))}. "
        f"TAO/USD observed: {html.escape(str(report['tao_usd_observed']))}. "
        f"Outcome horizon: {html.escape(str(report['outcome_horizon']))}.</p>",
    ]
    if error:
        lines.append(f'<p class="note">{html.escape(error)}</p>')
    if notice:
        lines.append(f'<p class="note">{html.escape(notice)}</p>')
    lines.append(
        '<form class="settings" method="post" action="/btss/learning">'
        "<fieldset><legend>Blocked search</legend>"
        '<label>Strategy<input name="strategy" value="momentum"></label>'
        '<label>Parent version id<input name="parent_version_id" inputmode="numeric"></label>'
        '<label>Method<select name="method"><option>grid</option><option>random</option></select></label>'
        '<label>Seed<input name="seed" value="1" inputmode="numeric"></label>'
        '<label>Budget<input name="budget" value="1" inputmode="numeric"></label>'
        '<label>Field<input name="axis" value="ema_fast"></label>'
        '<label>Low<input name="low" value="8" inputmode="numeric"></label>'
        '<label>High<input name="high" value="10" inputmode="numeric"></label>'
        '<label>Step<input name="step" value="2" inputmode="numeric"></label>'
        '<label>Locked field<input name="locked" value="ema_slow"></label>'
        '<label>Objective<input name="objective" placeholder="Leave blank. Coefficients stay unset."></label>'
        '<button type="submit" name="action" value="experiment">Record blocked search</button>'
        "</fieldset></form>"
    )
    if experiments:
        body = []
        for row in experiments:
            body.append(
                [
                    str(row.id),
                    html.escape(row.strategy_id),
                    html.escape(row.method),
                    html.escape(row.status),
                    html.escape(row.failure or ""),
                    (
                        f'<form method="post" action="/btss/learning"><input type="hidden" name="experiment_id" value="{row.id}">'
                        '<button type="submit" name="action" value="cancel">Cancel</button></form>'
                    ),
                ]
            )
        lines.append(table(["Id", "Strategy", "Method", "Status", "Failure", ""], body))
    else:
        lines.append('<p class="muted">No search is stored.</p>')
    return page("Learning", section("Data gate", "".join(lines)), active="/btss/learning")


def apply_learning_post(session: Session, form: dict[str, str]) -> tuple[int, str]:
    if form.get("action") == "cancel":
        cancel_experiment(session, _integer("experiment_id", form.get("experiment_id")))
        return 200, render_learning(session, notice="The search was cancelled. Completed rows stay completed.")
    if (form.get("objective") or "").strip():
        return 400, render_learning(session, error="Objective coefficients stay unset.")
    parent_id = _integer("parent_version_id", form.get("parent_version_id"))
    start_experiment(
        session,
        form.get("strategy") or "",
        parent_id,
        (Axis(form.get("axis") or "", _integer("low", form.get("low")), _integer("high", form.get("high")), _integer("step", form.get("step"))),),
        frozenset(part for part in (form.get("locked") or "").split(",") if part),
        method=form.get("method") or "",
        budget=_integer("budget", form.get("budget")),
        seed=_integer("seed", form.get("seed")),
        created_at=datetime.now(timezone.utc),
    )
    return 200, render_learning(session, notice="The search is blocked. No model was fit.")


def render_compare(session: Session) -> str:
    runs, _ = list_runs(session, limit=1, cursor_id=None, started_from=None, started_to=None)
    versions = list(session.scalars(select(Strategy).order_by(Strategy.id)))
    lines = [
        f'<p class="note">{html.escape(_NOTE)} This page does not choose a winner.</p>',
        '<p class="note">No stored simulation is scored here. Training and holdout metrics stay unstated when a run does not exist.</p>'
        if not runs
        else f'<p class="note">A simulation row exists ({html.escape(str(runs[0].id))}, {html.escape(runs[0].status)}). It is not a winner.</p>',
    ]
    body = []
    for strategy in versions:
        chosen = selected_configuration(session, strategy.id)
        body.append(
            [
                html.escape(strategy.id),
                html.escape(strategy.validation_status),
                "none" if chosen is None else html.escape(chosen.normalized.canonical),
            ]
        )
    if body:
        lines.append(table(["Strategy", "Validation", "Selected canonical JSON"], body))
    else:
        lines.append('<p class="muted">No strategy configuration is stored.</p>')
    return page("Comparison", section("Configurations", "".join(lines)), active="/btss/compare")


def _form(name: str, item, values: dict[str, Any], hypothesis: str | None, origin: str | None) -> str:
    fields = []
    for field in item.fields:
        fields.append(_input(field, values.get(field.key, field.default)))
    if not fields:
        fields.append("<p>This rule accepts no parameters.</p>")
    origin_value = origin or "HUMAN"
    options = "".join(
        f'<option{" selected" if choice == origin_value else ""}>{choice}</option>'
        for choice in ("HUMAN", "AI_ASSISTED", "OPTIMIZER")
    )
    return (
        f'<form class="settings" method="post" action="/btss/settings/{html.escape(name)}">'
        f"<fieldset><legend>{html.escape(name)}</legend>"
        f'<label>Hypothesis<textarea name="hypothesis" rows="3" required>{html.escape(hypothesis or "")}</textarea></label>'
        f'<label>Origin<select name="origin">{options}</select></label>'
        + "".join(fields)
        + '<label><span>Reviewed</span><input type="checkbox" name="reviewed" value="yes"> I reviewed these research settings.</label>'
        '<button type="submit" name="action" value="check">Check</button> '
        '<button type="submit" name="action" value="save">Save</button>'
        "</fieldset></form>"
    )


def _input(field, value: Any) -> str:
    label = f"{field.label} ({field.unit})"
    hint = field.description
    if field.required and field.default is None:
        hint = f"Required. No default. {hint}"
    if field.value_type == "intervals":
        chosen = set(value or [])
        boxes = "".join(
            f'<label><input type="checkbox" name="window_{html.escape(name)}" value="on"{" checked" if name in chosen else ""}> {html.escape(name)}</label>'
            for name in FLOW_WINDOWS
        )
        return f"<fieldset><legend>{html.escape(label)}</legend>{boxes}<p>{html.escape(hint)}</p></fieldset>"
    if field.value_type == "factors":
        chosen = set(value or [])
        boxes = "".join(
            f'<label><input type="checkbox" name="factor_{html.escape(name)}" value="on"{" checked" if name in chosen else ""}> {html.escape(name)}</label>'
            for name in FUSION_FACTORS
        )
        return f"<fieldset><legend>{html.escape(label)}</legend>{boxes}<p>{html.escape(hint)}</p></fieldset>"
    if field.value_type == "boolean":
        checked = " checked" if value is True else ""
        return (
            f'<label>{html.escape(label)}<input type="checkbox" name="{html.escape(field.key)}" value="on"{checked}></label>'
            f"<p>{html.escape(hint)}</p>"
        )
    if field.value_type == "label_map":
        text = "" if value in (None, {}) else json.dumps(value, sort_keys=True)
        return (
            f'<label>{html.escape(label)}<textarea name="{html.escape(field.key)}" rows="4">{html.escape(text)}</textarea></label>'
            f"<p>{html.escape(hint)}</p>"
        )
    if field.value_type == "rao_list":
        text = "" if not value else ",".join(str(item) for item in value)
    else:
        text = "" if value is None else format(value, "f") if isinstance(value, Decimal) else str(value)
    return (
        f'<label>{html.escape(label)}<input name="{html.escape(field.key)}" value="{html.escape(text)}"></label>'
        f"<p>{html.escape(hint)}</p>"
    )


def _fixed(item) -> str:
    rows = [[html.escape(rule.name), html.escape(rule.statement)] for rule in item.fixed]
    return section("Fixed rules", table(["Rule", "Statement"], rows) if rows else "<p>No fixed rule is listed.</p>")


def _context(item) -> str:
    rows = [[html.escape(reading.name), html.escape(reading.statement)] for reading in item.context]
    return section("Evaluation inputs", table(["Input", "Statement"], rows) if rows else "<p>No extra input is listed.</p>")


def _history(name: str, versions, chosen) -> str:
    if not versions:
        return section("History", '<p class="muted">No configuration is stored.</p>')
    rows = []
    for version in versions:
        selected = chosen is not None and chosen.version_id == version.id
        rows.append(
            [
                html.escape(version.version),
                html.escape(version.origin or ""),
                "" if version.parent_version_id is None else str(version.parent_version_id),
                "yes" if selected else "no",
                (
                    f'<form method="post" action="/btss/settings/{html.escape(name)}">'
                    f'<input type="hidden" name="version_id" value="{version.id}">'
                    '<button type="submit" name="action" value="select">Select</button></form>'
                ),
            ]
        )
    return section("History", table(["Version", "Origin", "Parent", "Selected", ""], rows))


def _reviews(session: Session, version_ids: list[int]) -> str:
    note = "A review records evidence. It does not mark the strategy VALIDATED and it does not authorize paper trading."
    if not version_ids:
        return section("Review", f'<p class="note">{html.escape(note)}</p>')
    rows = list(
        session.scalars(select(StrategyReview).where(StrategyReview.version_id.in_(version_ids)).order_by(StrategyReview.id.desc()))
    )
    body = f'<p class="note">{html.escape(note)}</p>'
    if not rows:
        return section("Review", body + '<p class="muted">No review is stored.</p>')
    table_rows = [
        [str(row.version_id), html.escape(row.status), "false", html.escape(row.evidence)]
        for row in rows
    ]
    return section("Review", body + table(["Version", "Review", "Execution", "Evidence"], table_rows))


def _range_form(versions) -> str:
    if not versions:
        return section("Research run", '<p class="muted">Save a configuration before choosing a block range.</p>')
    options = "".join(f'<option value="{row.id}">{html.escape(row.version)}</option>' for row in versions)
    return section(
        "Research run",
        '<p class="note">A gapped range stores nothing. A stored range writes unvalidated signals and does not move the strategy checkpoint.</p>'
        '<form class="settings" method="post">'
        f'<label>Version<select name="version_id">{options}</select></label>'
        '<label>Start block<input name="start_block" inputmode="numeric"></label>'
        '<label>End block<input name="end_block" inputmode="numeric"></label>'
        '<button type="submit" name="action" value="range">Run research</button>'
        "</form>",
    )


def _parameters(item, form: dict[str, str]) -> dict[str, object]:
    raw: dict[str, object] = {}
    for field in item.fields:
        if field.value_type == "intervals":
            raw[field.key] = [name for name in FLOW_WINDOWS if form.get(f"window_{name}") == "on"]
            continue
        if field.value_type == "factors":
            raw[field.key] = [name for name in FUSION_FACTORS if form.get(f"factor_{name}") == "on"]
            continue
        if field.value_type == "boolean":
            raw[field.key] = form.get(field.key) == "on"
            continue
        if field.value_type == "label_map":
            text = form.get(field.key, "").strip()
            if text:
                raw[field.key] = json.loads(text)
            continue
        if field.value_type == "rao_list":
            text = form.get(field.key, "").strip()
            if not text:
                continue
            values: list[object] = []
            for part in text.split(","):
                piece = part.strip()
                values.append(int(piece) if piece.isdigit() else piece)
            raw[field.key] = values
            continue
        text = form.get(field.key, "").strip()
        if text == "":
            continue
        if field.value_type == "integer" and text.lstrip("-").isdigit():
            raw[field.key] = int(text)
        else:
            raw[field.key] = text
    return raw


def _latest_stored(session: Session, version_id: int):
    from app.strategy.configuration import load_version

    return load_version(session, version_id)


def _integer(key: str, value: str | None) -> int:
    if value is None or not value.strip().lstrip("-").isdigit():
        raise ConfigError(key)
    return int(value)
