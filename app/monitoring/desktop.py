"""Observe the five desktop system units. Read only named properties and worker logs."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import monotonic_ns

UNITS = ("live", "analytics", "strategies", "paper", "research")
SECOND = timedelta(seconds=1)


def host_status() -> dict:
    result = {}
    for role in UNITS:
        unit = f"btis-desktop-{role}.service"
        args = ["systemctl", "show", "--no-pager", "--property=LoadState,ActiveState,ActiveEnterTimestampMonotonic,NRestarts", unit]
        fields = {}
        try:
            reply = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=4, check=False)
            if reply.returncode == 0:
                fields = dict(line.split("=", 1) for line in reply.stdout.splitlines() if "=" in line)
        except (OSError, subprocess.TimeoutExpired):
            pass
        loaded = fields.get("LoadState") == "loaded"
        state = fields.get("ActiveState") if loaded else None
        started = fields.get("ActiveEnterTimestampMonotonic", "")
        uptime = None
        now_us = monotonic_ns() // 1000
        if state == "active" and started.isdigit() and 0 < int(started) <= now_us:
            uptime = (now_us - int(started)) // 1_000_000
        restarts = fields.get("NRestarts", "")
        result[unit] = {
            "observed_at": datetime.now(timezone.utc).isoformat(), "source": " ".join(args),
            "active_state": state, "uptime_seconds": uptime,
            "restart_count": int(restarts) if loaded and restarts.isdigit() else None,
        }
    return result


def _heartbeat(role, status, message):
    if role == "paper":
        return message.startswith("paper pass status=running ")
    if role in {"analytics", "strategies"}:
        return status in {"processed", "evaluated", "up_to_date", "waiting_for_bar", "no_decision"}
    return status == "heartbeat_ok"


def service_periods(directory: Path, role: str, start: datetime, middle: datetime, end: datetime) -> list[dict]:
    """Count observed JSON records, not incidents inferred from a silent or missing file."""
    path = directory / f"{role}.log"
    periods = [{
        "source": f"{path.name}: JSON ts in [start,end); scope=current retained file",
        "observed_records": 0, "observed_errors": 0, "observed_exceptions": 0,
        "observed_db_failures": 0, "db_recoveries": [], "last_successful_heartbeat": None,
        "open_db_failure_since": None, "lines": None,
    } for _ in range(2)]
    failed = heartbeat = None
    last_time = None
    with_file = True
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line_no, line in enumerate(stream, 1):
                try:
                    row = json.loads(line)
                    stamp = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
                    if stamp.tzinfo is None or row.get("process") != role:
                        continue
                except (AttributeError, KeyError, TypeError, ValueError):
                    continue
                if not isinstance(row.get("level"), str) or any(
                    row.get(key) is not None and not isinstance(row[key], str) for key in ("status", "message", "error_class")
                ):
                    continue
                if stamp >= end:
                    continue
                # An unordered retained log cannot establish outage durations or daily coverage.
                if last_time is not None and stamp < last_time:
                    with_file = False
                    break
                last_time = stamp
                index = int(stamp >= middle)
                block = periods[index]
                level, status = row.get("level"), row.get("status")
                message = str(row.get("message", ""))
                success = level == "INFO" and _heartbeat(role, status, message)
                failure = (row.get("error_class") in {"DatabaseUnavailable", "ConnectionFailure"}
                           or message.lower().startswith("database unavailable")
                           or (row.get("error_class") == "OperationalError" and any(term in message.lower()
                               for term in ("connection refused", "connection failed", "server closed the connection"))))
                if failure and failed is None:
                    failed = (stamp, line_no)
                in_period = stamp >= start
                if failed and not failure and (success or (level == "INFO" and message == "preflight ok")):
                    if in_period:
                        block["db_recoveries"].append({
                            "failed_at": failed[0].isoformat(), "recovered_at": stamp.isoformat(),
                            "seconds": (stamp - failed[0]) // SECOND, "lines": [failed[1], line_no],
                        })
                    failed = None
                if success:
                    heartbeat = {"at": stamp.isoformat(), "line": line_no}
                if in_period:
                    block["observed_records"] += 1
                    block["observed_errors"] += int(level in {"ERROR", "CRITICAL"})
                    block["observed_exceptions"] += int(bool(row.get("error_class")))
                    block["observed_db_failures"] += int(failure)
                    block["lines"] = [block["lines"][0] if block["lines"] else line_no, line_no]
                for cutoff in periods[index:]:
                    cutoff["last_successful_heartbeat"] = heartbeat
                    cutoff["open_db_failure_since"] = failed[0].isoformat() if failed else None
    except OSError:
        with_file = False
    for block in periods:
        if not with_file or not block["observed_records"]:
            for key in ("observed_errors", "observed_exceptions", "observed_db_failures", "db_recoveries"):
                block[key] = None
        if not with_file:
            for key in ("observed_records", "last_successful_heartbeat", "open_db_failure_since", "lines"):
                block[key] = None
        durations = block["db_recoveries"] or []
        block["longest_observed_recovery_seconds"] = max((r["seconds"] for r in durations), default=None)
    return periods
