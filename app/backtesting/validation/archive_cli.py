"""Write-once local experiment records. No settings, database, network or signing provider."""

import hashlib
import json
import os
import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.analytics.quant_archive import Archive
from app.application.score_publication import payload_checksum
from app.backtesting.execution.runtime_quote import accepted_specs
from app.backtesting.validation.study import Design, freeze, holdout
from app.strategy.adaptive_portfolio import PortfolioPolicy


def implementation():
    # A Git commit alone does not identify an uncommitted working tree.
    root = Path(__file__).resolve().parents[2]
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return {"app_python_sha256": digest.hexdigest(), "python": platform.python_version(), "runtime_specs": sorted(accepted_specs()),
            "dependencies": {name: version(name) for name in ("numpy", "pydantic", "pydantic-core", "SQLAlchemy")}}


def canonical(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_once(path, document):
    """Publish only complete output, without replacing an older run on retry or collision."""
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(canonical(document) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.link(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def run(args):
    target = args.manifest
    if args.command == "validation-holdout":
        target = target.with_name(target.name + ".holdout.json")
    if target.exists():
        raise ValueError("experiment output already exists; not opening evaluation data or overwriting the record")
    code = implementation()
    development = Archive.model_validate_json(args.development.read_bytes())
    if args.command == "validation-freeze":
        policy = PortfolioPolicy.model_validate_json(args.policy.read_bytes())
        plan = Design(args.fold_slots, args.embargo_slots, args.holdout_slots)
        report = freeze(development, policy, plan, code)
        fingerprint = payload_checksum(canonical(report))
        output = {"manifest_sha256": fingerprint, "experiment": report}
    else:
        with args.manifest.open("rb") as source:
            # Serialize concurrent unblinding of one manifest on the local Linux research host.
            if os.name == "posix":
                import fcntl
                try:
                    fcntl.flock(source, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise ValueError("another process is scoring this manifest") from None
            if target.exists():
                raise ValueError("holdout result already exists")
            stored = json.load(source)
            if not isinstance(stored, dict) or not isinstance(stored.get("experiment"), dict):
                raise ValueError("invalid validation manifest")
            report = stored["experiment"]
            fingerprint = payload_checksum(canonical(report))
            if stored.get("manifest_sha256") != fingerprint:
                raise ValueError("manifest integrity check failed")
            def load_future():
                return Archive.model_validate_json(args.holdout.read_bytes())
            output = {**holdout(report, development, load_future, code), "manifest_sha256": fingerprint}
            write_once(target, output)
            return {"path": str(target), "phase": output["phase"], "manifest_sha256": fingerprint}
    write_once(target, output)
    return {"path": str(target), "phase": output.get("phase", "frozen_development"), "manifest_sha256": fingerprint}
