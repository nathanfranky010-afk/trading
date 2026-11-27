"""Certification registry. Every requirement starts unevaluated, and none is stored as a pass."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES, INGESTION
from app.backtesting.lifecycle import reactivate
from app.backtesting.metrics import measure
from app.backtesting.robustness import NOTE, describe
from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.blockchain.spec_gate import SUPPORTED_SPECS
from app.core.errors import ConfigError
from app.core.submission_scan import chain_execute, names_swap_quote
from app.database.models import Block, CollectionCheckpoint, CollectionJob, LiquidityEstimate, RuntimeUpgrade, SubnetPoolSnapshot
from app.database.models.btbs import CertificationRequirement, CertificationResult, ResearchApproval
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btes import ExecutionOrder
from app.database.models.btss import StrategySignal
from app.monitoring.incidents import Draft, record
from app.monitoring.status import evaluate as operational_status
from app.risk.decision import Policy
from app.risk.paper import PaperBook, paper

RULE_VERSION = "m16-cert-v1"
CHAIN_VERSION = "m16-chain-v1"
MATH_VERSION = "m16-math-v1"
TRACE_VERSION = "m16-trace-v1"
RECOVERY_VERSION = "m16-recovery-v1"
FRESHNESS_VERSION = "m16-freshness-v1"
SECURITY_VERSION = "m16-security-v1"
LATENCY_VERSION = "m16-latency-v1"
EXPERIMENT_VERSION = "m16-experiment-v1"
DECISION_VERSION = "m16-decision-v1"
PACKAGES = ("blockchain", "paper", "risk", "execution")
BANNED = (
    "submit_shielded",
    "submit_call",
    "submit_signature",
    "submit_signed",
    "sign_and_submit",
    "author_submit",
    "Keypair",
    "prepare_call",
    "bittensor.intents",
    ".execute(",
    "execution_enabled=True",
    "execution_enabled = True",
)
MISLABEL_START = 9_549_410
MISLABEL_END = 9_549_412
ENVIRONMENT = "btis_test"
EVIDENCE = "no certification evidence is stored"
INVALIDATION = "a later evidence row supersedes this one; this row is not updated"


@dataclass(frozen=True)
class Requirement:
    code: str
    critical: bool
    owner: str
    test_id: str
    depends_on: str | None


REQUIREMENTS = (
    Requirement("chain_continuity", True, "BTIS", "m16-chain-continuity", None),
    Requirement("runtime_compatibility", True, "BTIS", "m16-runtime", None),
    Requirement("fee_identity", True, "BTBS", "m16-fee-identity", None),
    Requirement("empty_ledger", True, "BTPS", "m16-empty-ledger", None),
    Requirement("signal_trace", True, "BTRS", "m16-signal-trace", None),
    Requirement("governance_gate", True, "BTSS", "m16-governance", None),
    Requirement("recovery", True, "BTIS", "m16-recovery", None),
    Requirement("freshness", True, "BTAS", "m16-freshness", None),
    Requirement("signing_isolation", True, "BTES", "m16-isolation", None),
    Requirement("paper_experiment", True, "BTPS", "m16-paper-experiment", None),
    Requirement("release_decision", True, "BTIS", "m16-release", "all critical requirements"),
    Requirement("ingestion_latency", False, "BTIS", "m16-ingestion-latency", None),
    Requirement("analytics_latency", False, "BTAS", "m16-analytics-latency", None),
    Requirement("signal_latency", False, "BTSS", "m16-signal-latency", None),
    Requirement("risk_latency", False, "BTRS", "m16-risk-latency", None),
    Requirement("paper_latency", False, "BTPS", "m16-paper-latency", None),
)


def certify_math(session: Session, operator: str, recorded_at: datetime) -> tuple[CertificationResult, CertificationResult]:
    """Check stored quote fees and the empty journal. A missing fee rate stays unevaluated."""
    if not operator.strip():
        raise ConfigError("operator")
    fee = _requirement_row(session, "fee_identity")
    ledger = _requirement_row(session, "empty_ledger")
    name = operator.strip()
    return (
        _stored(session, fee, MATH_VERSION, *_fees(session), name, recorded_at),
        _stored(session, ledger, MATH_VERSION, *_ledger(session), name, recorded_at),
    )


def _fees(session: Session) -> tuple[str, str]:
    quotes = list(session.scalars(select(LiquidityEstimate).order_by(LiquidityEstimate.block_number, LiquidityEstimate.size_rao)))
    checked = matched = unevaluated = 0
    for quote in quotes:
        rate = session.scalar(
            select(SubnetPoolSnapshot.fee_rate).where(
                SubnetPoolSnapshot.block_number == quote.block_number,
                SubnetPoolSnapshot.lifecycle_id == quote.lifecycle_id,
            )
        )
        if quote.fee_rao is None or rate is None:
            unevaluated += 1
            continue
        checked += 1
        expected = (int(quote.size_rao) * int(rate)) // FEE_RATE_DENOMINATOR
        if int(quote.fee_rao) == expected:
            matched += 1
    evidence = f"checked {checked}; matched {matched}; unevaluated {unevaluated}"
    if checked == 0:
        return "NOT_EVALUATED", evidence
    if matched == checked and unevaluated == 0:
        return "PASS", evidence
    if matched == checked:
        return "CONDITIONAL", evidence
    return "FAIL", evidence


def _ledger(session: Session) -> tuple[str, str]:
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if journal != 0:
        raise ConfigError("journal")
    report = measure(())
    sample = describe((), initial_tao_rao=0, extra_fee_tao_rao=None, trades=(), reserve_tao_rao=None)
    empty = (
        report.net_pnl_tao_rao is None
        and report.max_drawdown_tao_rao is None
        and report.volatility is None
        and report.sharpe is None
        and report.sortino is None
        and report.fees_tao_rao is None
        and report.turnover is None
        and sample.closed_trades == 0
        and sample.note == NOTE
    )
    evidence = (
        f"journal {journal}; net P&L empty; drawdown empty; volatility empty; "
        f"Sharpe empty; fees empty; turnover empty; closed trades {sample.closed_trades}"
    )
    if empty:
        return "PASS", evidence
    return "FAIL", evidence


def certify_trace(session: Session, operator: str, recorded_at: datetime) -> tuple[CertificationResult, CertificationResult]:
    """Trace one stored buy. A null expiry rejects it, and no paper account is opened."""
    if not operator.strip():
        raise ConfigError("operator")
    signal_requirement = _requirement_row(session, "signal_trace")
    governance_requirement = _requirement_row(session, "governance_gate")
    stored_signal = _existing(session, signal_requirement, TRACE_VERSION)
    stored_governance = _existing(session, governance_requirement, TRACE_VERSION)
    if stored_signal is not None and stored_governance is not None:
        return stored_signal, stored_governance
    name = operator.strip()
    return (
        _stored(session, signal_requirement, TRACE_VERSION, *_buy(session, recorded_at), name, recorded_at),
        _stored(session, governance_requirement, TRACE_VERSION, *_governance(session), name, recorded_at),
    )


def _buy(session: Session, recorded_at: datetime) -> tuple[str, str]:
    checkpoint = session.get(CollectionCheckpoint, "analytics_candles")
    if checkpoint is None or checkpoint.last_block is None:
        raise ConfigError("checkpoint")
    signal = session.scalar(
        select(StrategySignal)
        .where(StrategySignal.as_of_block == checkpoint.last_block, StrategySignal.action == "BUY")
        .order_by(StrategySignal.signal_id)
        .limit(1)
    )
    if signal is None:
        raise ConfigError("signal")
    policy = Policy()
    if policy.risk_budget is not None or policy.stop_distance is not None:
        raise ConfigError("risk_budget")
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    orders = int(session.scalar(select(func.count()).select_from(ExecutionOrder)) or 0)
    decision = paper(
        session,
        policy,
        signal.signal_id,
        PaperBook(
            evaluated_at=recorded_at,
            requested_rao=None,
            equity_rao=None,
            cash_rao=None,
            held_alpha_rao=None,
            peak_equity_rao=None,
            returns=None,
        ),
        adjust_cash=False,
    )
    if int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0) != accounts:
        raise ConfigError("account")
    if int(session.scalar(select(func.count()).select_from(ExecutionOrder)) or 0) != orders:
        raise ConfigError("order")
    if decision.verdict != "REJECT" or decision.permitted_rao is not None or decision.execution_enabled:
        raise ConfigError("approval")
    return "FAIL", f"btrs {decision.reason}; verdict {decision.verdict}; permitted empty; paper accounts {accounts}"


def _governance(session: Session) -> tuple[str, str]:
    present = session.scalar(select(func.to_regclass("btbs.governance_versions")))
    if present is None:
        return "FAIL", "btbs.governance_versions is absent; no paper account was opened"
    return "NOT_EVALUATED", "btbs.governance_versions is present; no approval row was read"


def certify_recovery(session: Session, operator: str, recorded_at: datetime) -> CertificationResult:
    """Record the paused archive job. An order restart is not evaluated, and the job is not restarted."""
    if not operator.strip():
        raise ConfigError("operator")
    requirement = _requirement_row(session, "recovery")
    existing = _existing(session, requirement, RECOVERY_VERSION)
    if existing is not None:
        return existing
    return _stored(session, requirement, RECOVERY_VERSION, *_recovery(session), operator.strip(), recorded_at)


def _recovery(session: Session) -> tuple[str, str]:
    job = session.get(CollectionJob, 109)
    if job is None:
        return "FAIL", "archive job 109 is absent"
    budget = "historical_references" if job.last_error and "historical_references" in job.last_error else "no historical budget error is stored"
    return "CONDITIONAL", f"archive job {job.id} cursor {job.cursor} status {job.status}; {budget}; order restart NOT_EVALUATED"


def certify_freshness(session: Session, operator: str, recorded_at: datetime) -> CertificationResult:
    """Record the analytics lag. Recovery time stays unevaluated, and no checkpoint is moved."""
    if not operator.strip():
        raise ConfigError("operator")
    requirement = _requirement_row(session, "freshness")
    existing = _existing(session, requirement, FRESHNESS_VERSION)
    if existing is not None:
        return existing
    state, evidence, lag = _freshness(session, recorded_at)
    if lag > 0:
        record(
            session,
            [Draft("analytics_checkpoint_behind", "warning", evidence, "Read the stored evidence. Nothing was restarted.")],
            recorded_at,
        )
    return _stored(session, requirement, FRESHNESS_VERSION, state, evidence, operator.strip(), recorded_at)


def _freshness(session: Session, recorded_at: datetime) -> tuple[str, str, int]:
    live = session.get(CollectionCheckpoint, INGESTION)
    candles = session.get(CollectionCheckpoint, CANDLES)
    if live is None or live.last_block is None or candles is None or candles.last_block is None:
        return "FAIL", "an analytics checkpoint is missing; recovery time NOT_EVALUATED", 0
    lag = int(live.last_block) - int(candles.last_block)
    btas = {row.system: row.status for row in operational_status(session, recorded_at)}["BTAS"]
    evidence = (
        f"analytics lag {lag}; live {live.last_block}; analytics {candles.last_block}; "
        f"BTAS {btas}; recovery time NOT_EVALUATED"
    )
    if lag > 0 or btas != "HEALTHY":
        return "FAIL", evidence, lag
    return "NOT_EVALUATED", evidence, lag


def certify_security(session: Session, operator: str, recorded_at: datetime) -> tuple[CertificationResult, CertificationResult]:
    """Record the signing scan and the missing approval gate. The scan does not open an account."""
    if not operator.strip():
        raise ConfigError("operator")
    isolation = _requirement_row(session, "signing_isolation")
    governance = _requirement_row(session, "governance_gate")
    stored_isolation = _existing(session, isolation, SECURITY_VERSION)
    stored_governance = _existing(session, governance, SECURITY_VERSION)
    if stored_isolation is not None and stored_governance is not None:
        return stored_isolation, stored_governance
    name = operator.strip()
    return (
        _stored(session, isolation, SECURITY_VERSION, *_isolation(), name, recorded_at),
        _stored(session, governance, SECURITY_VERSION, *_governance_gate(session), name, recorded_at),
    )


def signing_offenders() -> list[str]:
    """The Mission 10 source scan. A hit is a path and a line, never a secret."""
    offenders: list[str] = []
    for package in PACKAGES:
        for path in Path("app", package).rglob("*.py"):
            for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                code = line.split("#", 1)[0]
                stripped = code.strip()
                if stripped.startswith("import bittensor") or stripped.startswith("from bittensor"):
                    if path.name != "sdk.py" or package != "blockchain":
                        offenders.append(f"{path}:{line_number} imports bittensor")
                if names_swap_quote(code, path.name):
                    offenders.append(f"{path}:{line_number} names sim_swap")
                if package in {"paper", "execution"} and "submit_" in code:
                    offenders.append(f"{path}:{line_number} contains submit_")
                for token in BANNED:
                    present = chain_execute(code) if token == ".execute(" else token in code
                    if present:
                        offenders.append(f"{path}:{line_number} contains {token}")
    return offenders


def _isolation() -> tuple[str, str]:
    offenders = signing_offenders()
    if offenders:
        return "FAIL", f"signing scan found {len(offenders)} hits"
    return "PASS", "signing scan clear; paper and execution do not import bittensor or submit"


def _governance_gate(session: Session) -> tuple[str, str]:
    present = session.scalar(select(func.to_regclass("btbs.governance_versions")))
    opener = Path("app/paper/account.py").read_text(encoding="utf-8")
    reads_approval = "ResearchApproval" in opener
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if present is None or not reads_approval:
        refusal = "reactivate raises approval" if refused else "reactivate did not raise approval"
        return "FAIL", f"btbs.governance_versions is absent; open_account does not read an approval; {refusal}"
    return "NOT_EVALUATED", "an approval table is present; this phase does not grant one"


def certify_latency(session: Session, operator: str, recorded_at: datetime) -> tuple[CertificationResult, ...]:
    """Leave every unmeasured latency unevaluated. No throughput target is stored."""
    if not operator.strip():
        raise ConfigError("operator")
    name = operator.strip()
    rows = []
    for item in REQUIREMENTS:
        if not item.code.endswith("_latency"):
            continue
        requirement = _requirement_row(session, item.code)
        rows.append(_stored(session, requirement, LATENCY_VERSION, "NOT_EVALUATED", "not measured", name, recorded_at))
    return tuple(rows)


def certify_experiment(session: Session, operator: str, recorded_at: datetime) -> CertificationResult:
    """Record that no paper observation is open. No account is created."""
    if not operator.strip():
        raise ConfigError("operator")
    requirement = _requirement_row(session, "paper_experiment")
    existing = _existing(session, requirement, EXPERIMENT_VERSION)
    if existing is not None:
        return existing
    return _stored(session, requirement, EXPERIMENT_VERSION, *_experiment(session), operator.strip(), recorded_at)


def _experiment(session: Session) -> tuple[str, str]:
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    approved = int(
        session.scalar(select(func.count()).select_from(ResearchApproval).where(ResearchApproval.state == "approved")) or 0
    )
    numbers = list(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    missing = sum(right - left - 1 for left, right in zip(numbers, numbers[1:]) if right != left + 1)
    if accounts or approved:
        return "FAIL", f"paper accounts {accounts}; approved reviews {approved}"
    return "FAIL", f"not_opened; paper accounts 0; approved reviews 0; gap of {missing} blocks"


def decide(session: Session, operator: str, recorded_at: datetime) -> CertificationResult:
    """Decide controlled paper trading from the stored critical rows. Live execution stays unauthorized."""
    if not operator.strip():
        raise ConfigError("operator")
    requirement = _requirement_row(session, "release_decision")
    existing = _existing(session, requirement, DECISION_VERSION)
    if existing is not None:
        return existing
    return _stored(session, requirement, DECISION_VERSION, *_release(session), operator.strip(), recorded_at)


def _release(session: Session) -> tuple[str, str]:
    blockers: list[str] = []
    for item in REQUIREMENTS:
        if not item.critical or item.code == "release_decision":
            continue
        requirement = _requirement_row(session, item.code)
        latest = session.scalar(
            select(CertificationResult)
            .where(
                CertificationResult.requirement_id == requirement.id,
                CertificationResult.rule_version != RULE_VERSION,
            )
            .order_by(CertificationResult.id.desc())
            .limit(1)
        )
        if latest is None or latest.state != "PASS":
            blockers.append(f"{item.code} {'NOT_EVALUATED' if latest is None else latest.state}")
    if blockers:
        return "FAIL", "controlled paper trading FAIL; " + "; ".join(blockers) + "; live execution is not authorized"
    return "PASS", "controlled paper trading PASS; live execution is not authorized"


def _existing(session: Session, requirement: CertificationRequirement, rule_version: str) -> CertificationResult | None:
    return session.scalar(
        select(CertificationResult).where(
            CertificationResult.requirement_id == requirement.id,
            CertificationResult.rule_version == rule_version,
        )
    )


def certify_chain(session: Session, operator: str, recorded_at: datetime) -> tuple[CertificationResult, CertificationResult]:
    """Record the stored gap and the runtime reading. A gap is a failure, and no block is written."""
    if not operator.strip():
        raise ConfigError("operator")
    continuity = _requirement_row(session, "chain_continuity")
    runtime = _requirement_row(session, "runtime_compatibility")
    name = operator.strip()
    return (
        _stored(session, continuity, CHAIN_VERSION, *_continuity(session), name, recorded_at),
        _stored(session, runtime, CHAIN_VERSION, *_runtime(session), name, recorded_at),
    )


def _continuity(session: Session) -> tuple[str, str]:
    numbers = list(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(numbers, numbers[1:]) if right != left + 1]
    missing = sum(size for _, size in gaps)
    job = _archive_job(session, gaps[0][0] if gaps else (numbers[-1] if numbers else 0))
    cursor = "none" if job is None or job.cursor is None else job.cursor
    status = "none" if job is None else job.status
    job_id = "none" if job is None else str(job.id)
    live = session.get(CollectionCheckpoint, "live_blocks")
    analytics = session.get(CollectionCheckpoint, "analytics_candles")
    live_block = None if live is None else live.last_block
    analytics_block = None if analytics is None else analytics.last_block
    if not numbers:
        return "FAIL", "no block is stored"
    if missing:
        where = ", ".join(f"{size} after {left}" for left, size in gaps)
        return (
            "FAIL",
            f"gap of {missing} blocks ({where}); archive job {job_id} cursor {cursor} status {status}; "
            f"live checkpoint {live_block}; analytics checkpoint {analytics_block}",
        )
    return "FAIL", "no block gap is stored; parent hashes were not walked"


def _runtime(session: Session) -> tuple[str, str]:
    specs = list(session.scalars(select(Block.spec_version)))
    found = sorted({spec for spec in specs if spec is not None})
    unsupported = sorted({spec for spec in found if spec not in SUPPORTED_SPECS})
    upgrades = int(session.scalar(select(func.count()).select_from(RuntimeUpgrade)) or 0)
    reaches_493 = session.scalar(select(RuntimeUpgrade.id).where(RuntimeUpgrade.to_spec == 493))
    mislabeled = int(
        session.scalar(
            select(func.count())
            .select_from(Block)
            .where(Block.block_number.between(MISLABEL_START, MISLABEL_END), Block.spec_version == 493)
        )
        or 0
    )
    boundary = "a row reaches spec 493" if reaches_493 is not None else "no row reaches spec 493"
    evidence = (
        f"stored specs {found or 'none'}; unsupported {len(unsupported)}; "
        f"runtime_upgrades {upgrades}; {boundary}; blocks {MISLABEL_START}-{MISLABEL_END} labeled 493: {mislabeled}"
    )
    if unsupported or reaches_493 is None or mislabeled:
        return "FAIL", evidence
    return "NOT_EVALUATED", evidence


def _archive_job(session: Session, after_block: int) -> CollectionJob | None:
    jobs = list(
        session.scalars(
            select(CollectionJob)
            .where(CollectionJob.source == "archive", CollectionJob.kind == "blocks")
            .order_by(CollectionJob.id)
        )
    )
    covering = [
        job
        for job in jobs
        if job.start_block is not None and job.end_block is not None and job.start_block <= after_block + 1 <= job.end_block
    ]
    if covering:
        return covering[-1]
    return jobs[-1] if jobs else None


def _requirement_row(session: Session, code: str) -> CertificationRequirement:
    row = session.scalar(select(CertificationRequirement).where(CertificationRequirement.code == code))
    if row is None:
        raise ConfigError("registry")
    return row


def _stored(
    session: Session,
    requirement: CertificationRequirement,
    rule_version: str,
    state: str,
    evidence: str,
    operator: str,
    recorded_at: datetime,
) -> CertificationResult:
    existing = session.scalar(
        select(CertificationResult).where(
            CertificationResult.requirement_id == requirement.id,
            CertificationResult.rule_version == rule_version,
        )
    )
    if existing is not None:
        return existing
    row = CertificationResult(
        requirement_id=requirement.id,
        rule_version=rule_version,
        state=state,
        evidence=evidence,
        environment=ENVIRONMENT,
        invalidation=INVALIDATION,
        expires_at=None,
        operator=operator,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def register(session: Session, operator: str, recorded_at: datetime) -> tuple[CertificationResult, ...]:
    """Store one unevaluated reading per requirement. A second call returns the stored rows."""
    if not operator.strip():
        raise ConfigError("operator")
    rows = []
    for item in REQUIREMENTS:
        requirement = _requirement(session, item)
        rows.append(_result(session, requirement, operator.strip(), recorded_at))
    return tuple(rows)


def _requirement(session: Session, item: Requirement) -> CertificationRequirement:
    existing = session.scalar(select(CertificationRequirement).where(CertificationRequirement.code == item.code))
    if existing is not None:
        return existing
    row = CertificationRequirement(
        code=item.code,
        critical=item.critical,
        owner=item.owner,
        test_id=item.test_id,
        depends_on=item.depends_on,
    )
    session.add(row)
    session.flush()
    return row


def _result(session: Session, requirement: CertificationRequirement, operator: str, recorded_at: datetime) -> CertificationResult:
    existing = session.scalar(
        select(CertificationResult).where(
            CertificationResult.requirement_id == requirement.id,
            CertificationResult.rule_version == RULE_VERSION,
        )
    )
    if existing is not None:
        return existing
    row = CertificationResult(
        requirement_id=requirement.id,
        rule_version=RULE_VERSION,
        state="NOT_EVALUATED",
        evidence=EVIDENCE,
        environment=ENVIRONMENT,
        invalidation=INVALIDATION,
        expires_at=None,
        operator=operator,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
