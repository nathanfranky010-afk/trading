"""Record one research campaign request. A gapped window is not authorized."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES
from app.backtesting.certification import (
    certify_chain,
    certify_experiment,
    certify_freshness,
    certify_latency,
    certify_math,
    certify_recovery,
    certify_security,
    certify_trace,
    decide,
    register,
)
from app.backtesting.dataset import Request, build
from app.backtesting.hypotheses import baselines
from app.backtesting.lifecycle import reactivate
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob
from app.database.models.btas import MarketRegime
from app.database.models.btbs import (
    BacktestOptimizationTrial,
    BacktestRun,
    BacktestValidationFold,
    ResearchApproval,
    ResearchCampaign,
    ResearchCandidate,
    ResearchDataset,
    ResearchHypothesis,
    ResearchHypothesisRegistry,
    ResearchWorkflow,
    ResearchBudget,
    ResearchExperiment,
    ResearchStatistic,
    ResearchPriority,
    ResearchChampion,
    ResearchReproduction,
    ResearchPromotion,
    ResearchRecovery,
    CertificationResult,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy, StrategyVersion

RULE_VERSION = "m21-campaign-v1"
HYPOTHESIS_VERSION = "m21-hypothesis-v1"
WORKFLOW_VERSION = "m21-workflow-v1"
RESOURCE_VERSION = "m21-resource-v1"
EXPERIMENT_VERSION = "m21-experiment-v1"
STATISTICS_VERSION = "m21-statistics-v1"
PRIORITY_VERSION = "m21-priority-v1"
CANDIDATE_VERSION = "m21-candidate-v1"
COMPARISON_VERSION = "m21-comparison-v1"
REPRODUCTION_VERSION = "m21-reproduction-v1"
PROMOTION_VERSION = "m21-promotion-v1"
RECOVERY_VERSION = "m21-recovery-v1"
JOB_ID = 109
TEMPLATES = "hold_tao,buy_and_hold,momentum,mean_reversion"
STEPS = "data_readiness,dataset,features,candidate,search,backtest,walk_forward,statistics,liquidity,portfolio,artifacts,review"


def record_campaign(session: Session, operator: str, recorded_at: datetime) -> ResearchCampaign:
    """Store the unauthorized request. No budget is stored and no job is started."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchCampaign).where(ResearchCampaign.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    job = session.get(CollectionJob, JOB_ID)
    if job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("job")
    jobs_before = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    cursor = str(job.cursor)
    status = job.status
    start = session.scalar(select(func.min(Block.block_number)))
    candles = session.get(CollectionCheckpoint, CANDLES)
    if start is None or candles is None or candles.last_block is None:
        raise ConfigError("checkpoint")
    finish = int(candles.last_block)
    dataset = build(session, Request(int(start), finish), recorded_at)
    if dataset.status != "rejected" or dataset.rejection != "range_not_stored":
        raise ConfigError("dataset")
    stored = int(
        session.scalar(select(func.count()).select_from(Block).where(Block.block_number.between(int(start), finish))) or 0
    )
    gap = finish - int(start) + 1 - stored
    if gap < 1:
        raise ConfigError("dataset")
    fingerprint = _fingerprint(int(start), finish, gap, dataset.rejection)
    row = ResearchCampaign(
        rule_version=RULE_VERSION,
        research_dataset_id=dataset.id,
        state="not_authorized",
        authorized=False,
        started=False,
        governance_present=False,
        from_block=int(start),
        to_block=finish,
        gap_blocks=gap,
        budget_trials=None,
        memory_bytes=None,
        timeout_seconds=None,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status=status,
        fingerprint=fingerprint,
        evidence=(
            f"from {int(start)} to {finish}; rejection {dataset.rejection}; gap of {gap} blocks; "
            "btbs.governance_versions is absent; no compute budget is stored; no campaign was started; "
            f"job {JOB_ID} stays {status} at cursor {cursor}; fingerprint {fingerprint}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    jobs_after = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    if again is None or str(again.cursor) != cursor or again.status != status or jobs_after != jobs_before:
        raise ConfigError("job")
    return row


def record_hypotheses(session: Session, operator: str, recorded_at: datetime) -> ResearchHypothesisRegistry:
    """Store not_registered. The four templates are listed and none are bound."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(ResearchHypothesisRegistry).where(ResearchHypothesisRegistry.rule_version == HYPOTHESIS_VERSION)
    )
    if existing is not None:
        return existing
    names = ",".join(spec.strategy.name for spec in baselines())
    if names != TEMPLATES:
        raise ConfigError("template")
    stored = int(session.scalar(select(func.count()).select_from(ResearchHypothesis)) or 0)
    approvals = int(session.scalar(select(func.count()).select_from(ResearchApproval)) or 0)
    validated = int(session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0)
    if stored != 0:
        raise ConfigError("hypothesis")
    if approvals != 0:
        raise ConfigError("approval")
    if validated != 0:
        raise ConfigError("strategy")
    row = ResearchHypothesisRegistry(
        rule_version=HYPOTHESIS_VERSION,
        state="not_registered",
        template_names=TEMPLATES,
        template_count=4,
        stored_hypotheses=0,
        bound_hypotheses=0,
        generated_hypotheses=0,
        duplicate_rows=0,
        approvals=0,
        trading_authority=False,
        evidence=(
            f"templates {TEMPLATES}; stored hypotheses 0; bound 0; generated 0; duplicate rows 0; "
            "approvals 0; a duplicate count is not a trading approval"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    stored_after = int(session.scalar(select(func.count()).select_from(ResearchHypothesis)) or 0)
    approvals_after = int(session.scalar(select(func.count()).select_from(ResearchApproval)) or 0)
    if stored_after != 0 or approvals_after != 0:
        raise ConfigError("hypothesis")
    return row


def record_workflow(session: Session, operator: str, recorded_at: datetime) -> ResearchWorkflow:
    """Store not_scheduled. Dataset construction, search, backtest, and walk-forward are not run."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchWorkflow).where(ResearchWorkflow.rule_version == WORKFLOW_VERSION))
    if existing is not None:
        return existing
    job = session.get(CollectionJob, JOB_ID)
    if job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("job")
    before = _counts(session)
    cursor = str(job.cursor)
    status = job.status
    row = ResearchWorkflow(
        rule_version=WORKFLOW_VERSION,
        state="not_scheduled",
        steps=STEPS,
        scheduled_jobs=0,
        dataset_constructed=False,
        search_run=False,
        backtest_started=False,
        walk_forward_run=False,
        evidence=(
            f"steps {STEPS}; scheduled jobs 0; dataset construction not run; search not run; "
            "backtest not run; walk-forward not run; "
            f"job {JOB_ID} stays {status} at cursor {cursor}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    if again is None or str(again.cursor) != cursor or again.status != status or _counts(session) != before:
        raise ConfigError("workflow")
    return row


def record_budget(session: Session, operator: str, recorded_at: datetime) -> ResearchBudget:
    """Store not_budgeted. A retry returns the same row and does not record a spend."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchBudget).where(ResearchBudget.rule_version == RESOURCE_VERSION))
    if existing is not None:
        return existing
    job = session.get(CollectionJob, JOB_ID)
    if job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("job")
    jobs_before = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    cursor = str(job.cursor)
    status = job.status
    row = ResearchBudget(
        rule_version=RESOURCE_VERSION,
        state="not_budgeted",
        experiment_limit=None,
        concurrency=None,
        memory_bytes=None,
        storage_bytes=None,
        timeout_seconds=None,
        spent_trials=None,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status=status,
        evidence=(
            "experiment limit empty; concurrency empty; memory empty; storage empty; timeout empty; "
            "no spend is stored; a retry returns the stored row; "
            f"job {JOB_ID} stays {status} at cursor {cursor}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    jobs_after = int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0)
    if again is None or str(again.cursor) != cursor or again.status != status or jobs_after != jobs_before:
        raise ConfigError("job")
    return row


def record_experiment(session: Session, operator: str, recorded_at: datetime) -> ResearchExperiment:
    """Store not_run. Search and the backtest engine are not invoked, and run 82 is not copied."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchExperiment).where(ResearchExperiment.rule_version == EXPERIMENT_VERSION))
    if existing is not None:
        return existing
    trials = int(session.scalar(select(func.count()).select_from(BacktestOptimizationTrial)) or 0)
    runs = int(session.scalar(select(func.count()).select_from(BacktestRun)) or 0)
    stored = session.get(BacktestRun, 82)
    if trials != 0 or stored is None or stored.net_pnl_rao is None:
        raise ConfigError("experiment")
    net = int(stored.net_pnl_rao)
    row = ResearchExperiment(
        rule_version=EXPERIMENT_VERSION,
        state="not_run",
        trials=0,
        run_count=runs,
        copied_run_id=None,
        test_pnl_rao=None,
        search_invoked=False,
        engine_added=False,
        evidence=(
            f"trials 0; backtest runs {runs}; search not invoked; no second backtest engine was added; "
            "run 82 is not a new experiment result"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(BacktestRun, 82)
    trials_after = int(session.scalar(select(func.count()).select_from(BacktestOptimizationTrial)) or 0)
    runs_after = int(session.scalar(select(func.count()).select_from(BacktestRun)) or 0)
    if again is None or int(again.net_pnl_rao) != net or trials_after != 0 or runs_after != runs:
        raise ConfigError("experiment")
    return row


def record_statistics(session: Session, operator: str, recorded_at: datetime) -> ResearchStatistic:
    """Store not_evaluated. The holdout is not searched and no significance is stored."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchStatistic).where(ResearchStatistic.rule_version == STATISTICS_VERSION))
    if existing is not None:
        return existing
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    if accepted != 0:
        raise ConfigError("statistics")
    row = ResearchStatistic(
        rule_version=STATISTICS_VERSION,
        state="not_evaluated",
        accepted_datasets=0,
        holdout_searched=False,
        cross_subnet=False,
        significance=None,
        multiple_testing_applied=False,
        evidence="accepted datasets 0; holdout not searched; cross_subnet false; no significance is stored",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    accepted_after = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    if accepted_after != 0:
        raise ConfigError("statistics")
    return row


def record_priority(session: Session, operator: str, recorded_at: datetime) -> ResearchPriority:
    """Store not_prioritized. Information gain stays empty and does not override validation or the budget."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchPriority).where(ResearchPriority.rule_version == PRIORITY_VERSION))
    if existing is not None:
        return existing
    scored = int(
        session.scalar(select(func.count()).select_from(ResearchStatistic).where(ResearchStatistic.significance.is_not(None)))
        or 0
    )
    spent = int(
        session.scalar(
            select(func.count()).select_from(ResearchBudget).where(
                ResearchBudget.spent_trials.is_not(None)
                | ResearchBudget.experiment_limit.is_not(None)
                | ResearchBudget.memory_bytes.is_not(None)
                | ResearchBudget.timeout_seconds.is_not(None)
            )
        )
        or 0
    )
    if scored != 0 or spent != 0:
        raise ConfigError("priority")
    before = (
        int(session.scalar(select(func.count()).select_from(ResearchStatistic)) or 0),
        int(session.scalar(select(func.count()).select_from(ResearchBudget)) or 0),
    )
    row = ResearchPriority(
        rule_version=PRIORITY_VERSION,
        state="not_prioritized",
        information_gain=None,
        overrides_validation=False,
        overrides_budget=False,
        evidence="information gain empty; the empty validation is unchanged; the empty budget is unchanged",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = (
        int(session.scalar(select(func.count()).select_from(ResearchStatistic)) or 0),
        int(session.scalar(select(func.count()).select_from(ResearchBudget)) or 0),
    )
    if after != before:
        raise ConfigError("priority")
    return row


def record_candidate(session: Session, operator: str, recorded_at: datetime) -> ResearchCandidate:
    """Store ineligible. Out-of-sample measurements stay empty and no confidence is stored."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchCandidate).where(ResearchCandidate.rule_version == CANDIDATE_VERSION))
    if existing is not None:
        return existing
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted")) or 0
    )
    regimes = int(session.scalar(select(func.count()).select_from(MarketRegime)) or 0)
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if accepted != 0 or regimes != 0 or journal != 0:
        raise ConfigError("candidate")
    row = ResearchCandidate(
        rule_version=CANDIDATE_VERSION,
        state="ineligible",
        test_pnl_rao=None,
        drawdown_rao=None,
        cost_rao=None,
        liquidity_rao=None,
        turnover=None,
        regime_robustness=None,
        confidence=None,
        evidence=(
            "accepted datasets 0; regime rows 0; journal entries 0; out-of-sample P&L empty; drawdown empty; "
            "costs empty; liquidity empty; turnover empty; regime robustness empty; no confidence is stored"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_champion(session: Session, operator: str, recorded_at: datetime) -> ResearchChampion:
    """Store not_compared. No challenger is promoted and no account is opened."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchChampion).where(ResearchChampion.rule_version == COMPARISON_VERSION))
    if existing is not None:
        return existing
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0:
        raise ConfigError("account")
    row = ResearchChampion(
        rule_version=COMPARISON_VERSION,
        state="not_compared",
        paper_accounts=0,
        challenger_promoted=False,
        paper_account_id=None,
        posted_rao=None,
        evidence="paper accounts 0; no challenger was promoted; no account was opened",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != 0:
        raise ConfigError("account")
    return row


def record_reproduction(session: Session, operator: str, recorded_at: datetime) -> ResearchReproduction:
    """Store not_reproduced. Every stored code hash is 0, so no replay is claimed."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(ResearchReproduction).where(ResearchReproduction.rule_version == REPRODUCTION_VERSION)
    )
    if existing is not None:
        return existing
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    if not hashes or any(code_hash != "0" for code_hash in hashes):
        raise ConfigError("strategy")
    row = ResearchReproduction(
        rule_version=REPRODUCTION_VERSION,
        state="not_reproduced",
        version_rows=len(hashes),
        code_hash_status="unverifiable",
        replayed=False,
        source_revision=None,
        evidence=(
            f"version rows {len(hashes)}; code hashes are 0; code hash unverifiable; "
            "no replay was run; no source revision is stored"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    if again != hashes:
        raise ConfigError("strategy")
    return row


def record_promotion(session: Session, operator: str, recorded_at: datetime) -> ResearchPromotion:
    """Store refused. Governance is absent and the Mission 16 decision stays FAIL."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchPromotion).where(ResearchPromotion.rule_version == PROMOTION_VERSION))
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    approvals = int(session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0)
    prior = {row.id: row.state for row in session.scalars(select(CertificationResult))}
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("promotion")
    register(session, operator, recorded_at)
    certify_chain(session, operator, recorded_at)
    certify_math(session, operator, recorded_at)
    certify_trace(session, operator, recorded_at)
    certify_recovery(session, operator, recorded_at)
    certify_freshness(session, operator, recorded_at)
    certify_security(session, operator, recorded_at)
    certify_latency(session, operator, recorded_at)
    certify_experiment(session, operator, recorded_at)
    decision = decide(session, operator, recorded_at)
    if decision.state != "FAIL" or decision.execution_enabled or "://" in decision.evidence:
        raise ConfigError("certification")
    for row in session.scalars(select(CertificationResult)):
        if row.id in prior and prior[row.id] != row.state:
            raise ConfigError("certification")
    row = ResearchPromotion(
        rule_version=PROMOTION_VERSION,
        decision_id=decision.id,
        state="refused",
        governance_present=False,
        activated=False,
        approving_decisions=approvals,
        evidence=(
            f"{decision.evidence}; btbs.governance_versions is absent; reactivate raises approval; "
            f"approving decisions {approvals}; no strategy was activated"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    approvals_after = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    if after != before or any(status == "VALIDATED" for _, status in after) or approvals_after != approvals:
        raise ConfigError("strategy")
    return row


def record_recovery(session: Session, operator: str, recorded_at: datetime) -> ResearchRecovery:
    """Store NOT_EVALUATED. Job 109 is read and left paused. No fault is injected."""
    raise ConfigError("superseded by docs/research-agent/SPEC_V2.md (decision 2026-12-06). This recorder inserts no row.")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ResearchRecovery).where(ResearchRecovery.rule_version == RECOVERY_VERSION))
    if existing is not None:
        return existing
    job = session.get(CollectionJob, JOB_ID)
    if job is None or job.cursor is None or job.status != "paused":
        raise ConfigError("job")
    cursor = str(job.cursor)
    status = job.status
    error = job.last_error or ""
    checkpoints = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    cited = "historical_references" if "historical_references" in error else "stored error has no historical_references marker"
    row = ResearchRecovery(
        rule_version=RECOVERY_VERSION,
        state="NOT_EVALUATED",
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status=status,
        checkpoint_rows=checkpoints,
        recovery_time="NOT_EVALUATED",
        fault_injected=False,
        worker_stopped=False,
        evidence=(
            f"archive job {JOB_ID} cursor {cursor} status {status}; {cited}; "
            f"checkpoints {checkpoints}; recovery time NOT_EVALUATED; "
            "no worker was stopped; no checkpoint was deleted; no fault was injected"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    if "://" in row.evidence:
        raise ConfigError("evidence")
    session.add(row)
    session.flush()
    if str(job.cursor) != cursor or job.status != status or (job.last_error or "") != error:
        raise ConfigError("job")
    after = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    if after != checkpoints:
        raise ConfigError("checkpoint")
    return row


def _counts(session: Session) -> tuple[int, int, int, int, int]:
    return (
        int(session.scalar(select(func.count()).select_from(CollectionJob)) or 0),
        int(session.scalar(select(func.count()).select_from(ResearchDataset)) or 0),
        int(session.scalar(select(func.count()).select_from(BacktestOptimizationTrial)) or 0),
        int(session.scalar(select(func.count()).select_from(BacktestRun)) or 0),
        int(session.scalar(select(func.count()).select_from(BacktestValidationFold)) or 0),
    )


def _fingerprint(start: int, finish: int, gap: int, rejection: str) -> str:
    payload = {
        "authorized": False,
        "budget_trials": None,
        "from_block": start,
        "gap_blocks": gap,
        "governance": "absent",
        "memory_bytes": None,
        "rejection": rejection,
        "rule_version": RULE_VERSION,
        "started": False,
        "timeout_seconds": None,
        "to_block": finish,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()
