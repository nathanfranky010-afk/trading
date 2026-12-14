"""Read-only UTC operational and paper report. Run with python -m app.monitoring.daily."""

from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.config.loader import live_read_database_url, paper_database_url
from app.core.errors import ConfigError
from app.monitoring.daily_data import WAREHOUSE_METRICS, chain_readings, differences, reading, warehouse_period
from app.monitoring.daily_paper import PAPER_METRICS, account_period
from app.monitoring.desktop import UNITS, host_status, service_periods
from app.paper.churn import REENTRY_COOLDOWN_BLOCKS
from app.paper.database import database_name, guarded_url

VERSION = "btis-desktop-daily-v1"
DAY = timedelta(days=1)


@contextmanager
def read_session(url):
    database_name(url)
    target = make_url(url)
    if target.drivername not in {"postgresql", "postgresql+psycopg"}:
        raise ConfigError("PostgreSQL test store required")
    engine = create_engine(target.set(drivername="postgresql+psycopg"), poolclass=NullPool,
                           isolation_level="REPEATABLE READ", connect_args={"connect_timeout": 5})
    try:
        with Session(engine, autoflush=False) as session:
            connection = session.connection()
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            actual = connection.exec_driver_sql("SELECT current_database()").scalar_one()
            if actual != target.database:
                raise ConfigError("connected database does not match guarded test store")
            yield session
            # Closing the session rolls back the snapshot. There is no commit path.
    finally:
        engine.dispose()


def _value(metrics, key):
    return metrics.get(key, {}).get("value")


def _alert(condition, source):
    state = "unknown" if condition is None else ("triggered" if condition else "clear")
    return {"state": state, "source": source}


def _positive(value, limit=0):
    return None if value is None else value > limit


def _any(values):
    if any(value is True for value in values):
        return True
    return None if None in values else False


def alerts(period, policy):
    data, paper = period["warehouse"]["metrics"], period["paper"]["metrics"]
    failures = [_positive(_value(data, "failed_database_samples"))]
    for service in period["services"].values():
        failures.append(_positive(service["observed_db_failures"]))
        if service["open_db_failure_since"]:
            failures.append(True)
    missing = None
    if period["warehouse"]["status"] == "ok":
        missing = _any([_value(data, "finalized_chain_head") is None, _value(data, "observed_blocks") == 0,
                        _positive(_value(data, "missing_interior_blocks")), _positive(_value(data, "missing_between_sampled_heads"))])
    count, pnl = _value(paper, "round_trips"), _value(paper, "closed_net_pnl_rao")
    violations = _positive(_value(paper, "cooldown_fill_violations"))
    if any(r["violated"] for r in period["paper"].get("reentries", [])):
        violations = True
    return {
        "cooldown_violation": _alert(violations, "paper.reentries; policy.cooldown_blocks"),
        "abnormal_turnover": _alert(_positive(_value(paper, "turnover_bps"), policy["turnover_alert_bps"]), "paper.turnover_bps vs policy"),
        "excessive_concentration": _alert(_positive(_value(paper, "largest_subnet_bps"), policy["concentration_alert_bps"]), "paper.largest_subnet_bps vs policy"),
        "stale_quotes": _alert(_positive(_value(data, "stale_quotes")), "warehouse.stale_quotes"),
        "negative_expectancy": _alert(pnl < 0 if count and pnl is not None else None, "paper.closed_net_pnl_rao / paper.round_trips"),
        "database_interruptions": _alert(_any(failures), "warehouse.failed_database_samples; services.observed_db_failures and open_db_failure_since"),
        "missing_chain_data": _alert(missing, "warehouse.finalized_chain_head, observed_blocks, missing_interior_blocks, missing_between_sampled_heads"),
    }


def _store_periods(store, load_url, periods, account_id, cooldown, observed_at):
    # Keep host evidence and the other store available when one store is offline.
    try:
        url = load_url()
        with read_session(url) as session:
            info = {"status": "ok", "database": database_name(url)}
            if store == "warehouse":
                info["at_collection"] = chain_readings(session, observed_at)
            results = []
            for start, end in periods:
                if store == "warehouse":
                    metrics, beats = warehouse_period(session, start, end)
                    results.append({"status": "ok", "metrics": metrics, "heartbeats": beats})
                else:
                    results.append(account_period(session, account_id, start, end, cooldown))
            return info, results
    except (ConfigError, SQLAlchemyError, ValueError) as exc:
        # DSNs and driver diagnostics can contain credentials; do not return exception text.
        keys = WAREHOUSE_METRICS if store == "warehouse" else PAPER_METRICS
        return {"status": "unavailable", "error_type": type(exc).__name__}, [
            {"status": "source_unavailable", "metrics": {k: reading(None, store + ": source unavailable") for k in keys}}
            for _ in periods
        ]


def discover_paper_account():
    """The newest running realtime paper account, or None when none is stored."""
    from sqlalchemy import select

    from app.database.models.btps import PaperAccount, PaperWorker

    try:
        url = guarded_url(paper_database_url) or live_read_database_url()
        with read_session(url) as session:
            return session.scalar(
                select(PaperAccount.id)
                .join(PaperWorker, PaperWorker.account_id == PaperAccount.id)
                .where(PaperAccount.mode == "REALTIME_PAPER", PaperWorker.status == "running")
                .order_by(PaperWorker.updated_at.desc(), PaperAccount.id.desc())
                .limit(1)
            )
    except (ConfigError, SQLAlchemyError, ValueError):
        return None


def build_report(day, account_id, directory, *, observed_at, cooldown=REENTRY_COOLDOWN_BLOCKS,
                 turnover_bps=10_000, concentration_bps=2_500):
    if observed_at.tzinfo is None:
        raise ValueError("observation time must be timezone-aware")
    if (account_id is not None and account_id < 1) or cooldown < 0 or turnover_bps < 0 or not 0 <= concentration_bps <= 10_000:
        raise ValueError("invalid account or monitoring threshold")
    midnight = datetime.combine(day, time.min, timezone.utc)
    if day == date.min or day >= observed_at.astimezone(timezone.utc).date():
        raise ValueError("choose a completed UTC day with a preceding day")
    windows = [(midnight - DAY, midnight), (midnight, midnight + DAY)]
    policy = {"version": VERSION, "cooldown_blocks": cooldown, "turnover_alert_bps": turnover_bps,
              "concentration_alert_bps": concentration_bps}
    host = host_status()
    logs = {role: service_periods(directory, role, midnight - DAY, midnight, midnight + DAY) for role in UNITS}
    warehouse_info, warehouse = _store_periods("warehouse", live_read_database_url, windows, account_id, cooldown, observed_at)
    if account_id is None:
        paper_info = {"status": "skipped", "reason": "no_active_paper_account"}
        paper = [
            {"status": "skipped", "metrics": {key: reading(None, "paper: no active account") for key in PAPER_METRICS}}
            for _ in windows
        ]
    else:
        paper_info, paper = _store_periods("paper", lambda: guarded_url(paper_database_url) or live_read_database_url(),
                                          windows, account_id, cooldown, observed_at)
    periods = []
    for i, (start, end) in enumerate(windows):
        services = {}
        for role in UNITS:
            log = logs[role][i]
            beat = warehouse[i].get("heartbeats", {}).get(role)
            last = log["last_successful_heartbeat"]
            if beat and (not last or datetime.fromisoformat(beat["at"]) > datetime.fromisoformat(last["at"])):
                log["last_successful_heartbeat"] = beat
            services[f"btis-desktop-{role}.service"] = log
        period = {"start": start.isoformat(), "end_exclusive": end.isoformat(),
                  "warehouse": warehouse[i], "paper": paper[i], "services": services}
        period["alerts"] = alerts(period, policy)
        periods.append(period)
    prior, current = periods
    delta = {store: differences(current[store]["metrics"], prior[store]["metrics"]) for store in ("warehouse", "paper")}
    delta["services"] = {}
    delta["alert_transitions"] = {
        name: {"from": prior["alerts"][name]["state"], "to": row["state"]}
        for name, row in current["alerts"].items() if row["state"] != prior["alerts"][name]["state"]
    }
    for unit in current["services"]:
        after, before = current["services"][unit], prior["services"][unit]
        delta["services"][unit] = {
            k: after[k] - before[k] if type(after[k]) is int and type(before[k]) is int else None
            for k in ("observed_errors", "observed_exceptions", "observed_db_failures", "longest_observed_recovery_seconds")
        }
    return {"schema": VERSION, "generated_at": observed_at.astimezone(timezone.utc).isoformat(), "account_id": account_id,
            "execution_enabled": False, "policy": policy, "sources": {"warehouse": warehouse_info, "paper": paper_info},
            "host_at_collection": host, "current": current, "prior": prior, "delta_current_minus_prior": delta}


def save_report(report, directory):
    directory.mkdir(exist_ok=True, parents=True)
    stamp = datetime.fromisoformat(report["generated_at"]).strftime("%Y%m%dT%H%M%S%fZ")
    account_label = report["account_id"] if report["account_id"] is not None else "none"
    target = directory / f"btis-daily-{report['current']['start'][:10]}-account-{account_label}-{stamp}.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.link(temporary, target)  # publish a complete file; never replace a previous report
        finally:
            temporary.unlink(missing_ok=True)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    now = datetime.now(timezone.utc)
    parser.add_argument("--date", type=date.fromisoformat, default=now.date() - DAY, help="completed UTC day; default yesterday")
    parser.add_argument("--account-id", type=int, default=None)
    parser.add_argument("--log-dir", type=Path, default=Path.home() / ".local/state/btis")
    parser.add_argument("--output-dir", type=Path, help="write a timestamped JSON file instead of standard output")
    parser.add_argument("--cooldown-blocks", type=int, default=REENTRY_COOLDOWN_BLOCKS)
    parser.add_argument("--turnover-alert-bps", type=int, default=10_000)
    parser.add_argument("--concentration-alert-bps", type=int, default=2_500)
    args = parser.parse_args(argv)
    account_id = args.account_id
    if account_id is None:
        raw = os.environ.get("BTIS_PAPER_ACCOUNT_ID", "").strip()
        if raw.isdigit():
            account_id = int(raw)
        elif raw:
            parser.exit(2, "BTIS_PAPER_ACCOUNT_ID is not an account id\n")
        else:
            account_id = discover_paper_account()
            if account_id is None:
                print("warning: no active paper account; paper checks skipped", file=sys.stderr)
    try:
        report = build_report(args.date, account_id, args.log_dir, observed_at=now, cooldown=args.cooldown_blocks,
                              turnover_bps=args.turnover_alert_bps, concentration_bps=args.concentration_alert_bps)
        if args.output_dir:
            print(save_report(report, args.output_dir))
        else:
            print(json.dumps(report, indent=2, allow_nan=False))
        triggered = [name for name, row in report["current"]["alerts"].items() if row.get("state") == "triggered"]
        from app.monitoring.notify import announce

        announce("daily", triggered, prefix="BTIS daily")
    except (OSError, ValueError) as exc:
        parser.exit(2, f"report unavailable: {exc}\n")
    paper_status = report["current"]["paper"]["status"]
    sources_ok = all(row["status"] in {"ok", "skipped"} for row in report["sources"].values())
    return 0 if sources_ok and paper_status in {"ok", "skipped"} else 1


if __name__ == "__main__":
    sys.exit(main())
