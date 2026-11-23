"""Record a stress dataset request. A gapped window is rejected and no return is filled."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.pipeline import CANDLES
from app.backtesting.dataset import Request, build
from app.backtesting.lifecycle import reactivate
from app.backtesting.metrics import measure
from app.blockchain.parse import FEE_RATE_DENOMINATOR
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint, CollectionJob, LiquidityEstimate, SubnetPoolSnapshot
from app.database.models.btas import SubnetCorrelation
from app.database.models.btbs import (
    ContagionReading,
    LiquidityCrisis,
    MonitoringLifecycle,
    ProtectionReading,
    StressDataset,
    StressDrawdown,
    StressLink,
    StressPromotion,
    StressRecovery,
    StressScenario,
    StressValidation,
    TailRiskEstimate,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import Strategy

RULE_VERSION = "m19-dataset-v1"
TAIL_VERSION = "m19-tail-v1"
SCENARIO_VERSION = "m19-scenario-v1"
LIQUIDITY_VERSION = "m19-liquidity-v1"
CONTAGION_VERSION = "m19-contagion-v1"
DRAWDOWN_VERSION = "m19-drawdown-v1"
PROTECTION_VERSION = "m19-protection-v1"
LINK_VERSION = "m19-link-v1"
VALIDATION_VERSION = "m19-validation-v1"
RECOVERY_VERSION = "m19-recovery-v1"
PROMOTION_VERSION = "m19-promotion-v1"
JOB_ID = 109


def record_dataset(session: Session, operator: str, recorded_at: datetime) -> StressDataset:
    """Store the rejected window from the first stored block through the analytics checkpoint."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StressDataset).where(StressDataset.rule_version == RULE_VERSION))
    if existing is not None:
        return existing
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
    fingerprint = _fingerprint(int(start), finish, gap, dataset.rejection, dataset.checksum)
    row = StressDataset(
        rule_version=RULE_VERSION,
        research_dataset_id=dataset.id,
        status="rejected",
        from_block=int(start),
        to_block=finish,
        gap_blocks=gap,
        filled_returns=0,
        return_rao=None,
        fingerprint=fingerprint,
        evidence=(
            f"from {int(start)} to {finish}; rejection {dataset.rejection}; gap of {gap} blocks; "
            f"filled returns 0; fingerprint {fingerprint}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _fingerprint(start: int, finish: int, gap: int, rejection: str, research_checksum: str) -> str:
    payload = {
        "filled_returns": 0,
        "from_block": start,
        "gap_blocks": gap,
        "rejection": rejection,
        "research_checksum": research_checksum,
        "return_rao": None,
        "rule_version": RULE_VERSION,
        "to_block": finish,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def record_tail(session: Session, operator: str, observed_at: datetime) -> TailRiskEstimate:
    """Store an unevaluated reading. No confidence level is chosen, and VaR is not a maximum loss."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(TailRiskEstimate).where(TailRiskEstimate.rule_version == TAIL_VERSION))
    if existing is not None:
        return existing
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if journal != 0:
        raise ConfigError("journal")
    row = TailRiskEstimate(
        rule_version=TAIL_VERSION,
        status="NOT_EVALUATED",
        observations=0,
        var_rao=None,
        expected_shortfall_rao=None,
        confidence_level=None,
        horizon=None,
        evidence=(
            f"observations 0; journal {journal}; VaR empty; Expected Shortfall empty; "
            "confidence level empty; horizon empty; VaR is not a maximum loss"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_scenarios(session: Session, operator: str, recorded_at: datetime) -> StressScenario:
    """Store not_observed. No decline is invented and no hypothetical path is a chain event."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StressScenario).where(StressScenario.rule_version == SCENARIO_VERSION))
    if existing is not None:
        return existing
    row = StressScenario(
        rule_version=SCENARIO_VERSION,
        state="not_observed",
        historical_scenarios=0,
        hypothetical_scenarios=0,
        observed_decline_rao=None,
        hypothetical_as_chain=False,
        evidence="historical scenarios 0; hypothetical scenarios 0; no hypothetical path is labeled as a chain event",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_liquidity_crisis(session: Session, operator: str, observed_at: datetime) -> LiquidityCrisis:
    """Store not_applied. The fee identity is checked, and a stored impact of zero is not an exit cost."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(LiquidityCrisis).where(LiquidityCrisis.rule_version == LIQUIDITY_VERSION))
    if existing is not None:
        return existing
    checked = matched = unevaluated = zero_impacts = null_impacts = 0
    quotes = session.scalars(select(LiquidityEstimate).order_by(LiquidityEstimate.block_number, LiquidityEstimate.size_rao))
    for quote in quotes:
        if quote.price_impact is None:
            null_impacts += 1
        elif quote.price_impact == 0:
            zero_impacts += 1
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
        if int(quote.fee_rao) == (int(quote.size_rao) * int(rate)) // FEE_RATE_DENOMINATOR:
            matched += 1
    if checked != matched or checked == 0:
        raise ConfigError("fee")
    row = LiquidityCrisis(
        rule_version=LIQUIDITY_VERSION,
        status="not_applied",
        quotes_checked=checked,
        quotes_matched=matched,
        quotes_unevaluated=unevaluated,
        zero_impacts=zero_impacts,
        null_impacts=null_impacts,
        capacity_rao=None,
        impact_measured=False,
        evidence=(
            f"checked {checked}; matched {matched}; unevaluated {unevaluated}; "
            f"stored impact 0 on {zero_impacts} quotes is not an exit cost; "
            f"empty impact {null_impacts}; capacity empty"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_contagion(session: Session, operator: str, observed_at: datetime) -> ContagionReading:
    """Store unavailable. No tail-dependence coefficient is chosen, and a correlation is not a cause."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ContagionReading).where(ContagionReading.rule_version == CONTAGION_VERSION))
    if existing is not None:
        return existing
    correlations = int(session.scalar(select(func.count()).select_from(SubnetCorrelation)) or 0)
    row = ContagionReading(
        rule_version=CONTAGION_VERSION,
        status="unavailable",
        correlation_rows=correlations,
        tail_dependence=None,
        evidence=f"correlation rows {correlations}; tail dependence empty; a correlation is not a cause",
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_drawdown(session: Session, operator: str, observed_at: datetime) -> StressDrawdown:
    """Store INSUFFICIENT_DATA. An empty ledger has no high-water mark, and run 82 is not copied."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StressDrawdown).where(StressDrawdown.rule_version == DRAWDOWN_VERSION))
    if existing is not None:
        return existing
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if accounts != 0 or journal != 0:
        raise ConfigError("journal")
    report = measure(())
    if report.net_pnl_tao_rao is not None or report.max_drawdown_tao_rao is not None or report.volatility is not None:
        raise ConfigError("drawdown")
    row = StressDrawdown(
        rule_version=DRAWDOWN_VERSION,
        status="INSUFFICIENT_DATA",
        paper_accounts=accounts,
        journal_entries=journal,
        net_pnl_rao=None,
        drawdown_rao=None,
        volatility=None,
        high_water_rao=None,
        copied_run_id=None,
        evidence=(
            f"paper accounts {accounts}; journal {journal}; net P&L empty; drawdown empty; "
            "volatility empty; no high-water mark; run 82 is not a portfolio drawdown"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_protection(session: Session, operator: str, recorded_at: datetime) -> ProtectionReading:
    """Store not_transitioned. No lifecycle row is written and exposure is not increased."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(ProtectionReading).where(ProtectionReading.rule_version == PROTECTION_VERSION))
    if existing is not None:
        return existing
    before = int(session.scalar(select(func.count()).select_from(MonitoringLifecycle)) or 0)
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("protection")
    row = ProtectionReading(
        rule_version=PROTECTION_VERSION,
        state="not_transitioned",
        lifecycle_rows=before,
        exposure_increased=False,
        exposure_rao=None,
        evidence=(
            f"lifecycle rows {before}; WATCH and SUSPENDED were not written; "
            "reactivate raises approval; NORMAL and PROTECT are not stored states; exposure was not increased"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = int(session.scalar(select(func.count()).select_from(MonitoringLifecycle)) or 0)
    if after != before:
        raise ConfigError("lifecycle")
    return row


def record_link(session: Session, operator: str, recorded_at: datetime) -> StressLink:
    """Store a refused link. No approving decision is written and no paper account is opened."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StressLink).where(StressLink.rule_version == LINK_VERSION))
    if existing is not None:
        return existing
    approvals = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    configured = int(
        session.scalar(
            select(func.count())
            .select_from(RiskPolicy)
            .where(RiskPolicy.risk_budget.is_not(None), RiskPolicy.stop_distance.is_not(None))
        )
        or 0
    )
    reason = "r and d are unset" if configured == 0 else "a stored budget is not applied"
    row = StressLink(
        rule_version=LINK_VERSION,
        state="refused",
        configured_policies=configured,
        approving_decisions=approvals,
        paper_accounts=accounts,
        risk_budget=None,
        stop_distance=None,
        paper_account_id=None,
        evidence=(
            f"configured policies {configured}; approving decisions {approvals}; paper accounts {accounts}; "
            f"{reason}; no approving risk decision was written; no paper account was opened"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after_approvals = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    after_accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after_approvals != approvals or after_accounts != accounts:
        raise ConfigError("link")
    return row


def record_validation(session: Session, operator: str, observed_at: datetime) -> StressValidation:
    """Store not_validated. No stored VaR is compared with the same implementation."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StressValidation).where(StressValidation.rule_version == VALIDATION_VERSION))
    if existing is not None:
        return existing
    stored = int(
        session.scalar(select(func.count()).select_from(TailRiskEstimate).where(TailRiskEstimate.var_rao.is_not(None)))
        or 0
    )
    observations = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    row = StressValidation(
        rule_version=VALIDATION_VERSION,
        status="not_validated",
        stored_var_rows=stored,
        observations=observations,
        compared_to_self=False,
        coverage=None,
        evidence=(
            f"stored VaR rows {stored}; observations {observations}; "
            "an implementation was not compared with itself; an inadequate sample is not a success"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_recovery(session: Session, operator: str, observed_at: datetime) -> StressRecovery:
    """Store NOT_EVALUATED. Job 109 is read and left unchanged. No checkpoint is deleted."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StressRecovery).where(StressRecovery.rule_version == RECOVERY_VERSION))
    if existing is not None:
        return existing
    job = session.get(CollectionJob, JOB_ID)
    if job is None or job.cursor is None or job.status is None:
        raise ConfigError("job")
    cursor = int(job.cursor)
    status = job.status
    error = job.last_error or ""
    checkpoints = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    cited = "historical_references" if "historical_references" in error else "stored error has no historical_references marker"
    row = StressRecovery(
        rule_version=RECOVERY_VERSION,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status=status,
        checkpoint_rows=checkpoints,
        recovery_time="NOT_EVALUATED",
        fault_injected=False,
        evidence=(
            f"archive job {JOB_ID} cursor {cursor} status {status}; {cited}; "
            f"checkpoints {checkpoints}; recovery time NOT_EVALUATED; "
            "no checkpoint was deleted; no fault was injected"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if int(job.cursor) != cursor or job.status != status or (job.last_error or "") != error:
        raise ConfigError("job")
    after = int(session.scalar(select(func.count()).select_from(CollectionCheckpoint)) or 0)
    if after != checkpoints:
        raise ConfigError("checkpoint")
    return row


def record_promotion(session: Session, operator: str, requested_at: datetime) -> StressPromotion:
    """Store a refused promotion. A lower estimated loss is not a reason to activate."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(StressPromotion).where(StressPromotion.rule_version == PROMOTION_VERSION))
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    try:
        reactivate(session, None, "momentum")
    except ConfigError as exc:
        refused = "approval" in str(exc)
    else:
        refused = False
    if not refused:
        raise ConfigError("promotion")
    absence = "absent" if not present else "present"
    row = StressPromotion(
        rule_version=PROMOTION_VERSION,
        state="refused",
        governance_present=present,
        activated=False,
        estimated_loss_rao=None,
        evidence=(
            f"btbs.governance_versions is {absence}; reactivate raises approval; "
            "a lower estimated loss is not a reason to activate"
        ),
        operator=operator.strip(),
        requested_at=requested_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    if after != before or any(status == "VALIDATED" for _, status in after):
        raise ConfigError("strategy")
    return row
