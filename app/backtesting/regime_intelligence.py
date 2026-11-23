"""Record a regime dataset request. A gapped window is rejected and no label is filled."""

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
from app.backtesting.lifecycle import reactivate
from app.backtesting.metrics import measure
from app.core.errors import ConfigError
from app.database.models import Block, CollectionCheckpoint
from app.database.models.btas import MarketRegime, SubnetCorrelation
from app.database.models.btbs import (
    BacktestValidationFold,
    RegimeAdaptation,
    RegimeCertification,
    RegimeClassification,
    RegimeComparison,
    RegimeDataset,
    RegimeForecast,
    RegimeModelLifecycle,
    RegimePredictiveRisk,
    RegimeSuitability,
    RegimeTaxonomy,
    RegimeTransition,
    RegimeWalk,
    ResearchDataset,
    TailRiskEstimate,
    CertificationResult,
)
from app.database.models.btps import PaperAccount, PaperEntry
from app.database.models.btrs import RiskDecision
from app.database.models.btss import Strategy, StrategyVersion

RULE_VERSION = "m20-dataset-v1"
TAXONOMY_VERSION = "m20-taxonomy-v1"
CLASSIFICATION_VERSION = "m20-classification-v1"
TRANSITION_VERSION = "m20-transition-v1"
FORECAST_VERSION = "m20-forecast-v1"
SUITABILITY_VERSION = "m20-suitability-v1"
PREDICTIVE_VERSION = "m20-predictive-v1"
ADAPTATION_VERSION = "m20-adaptation-v1"
WALK_VERSION = "m20-walk-v1"
COMPARISON_VERSION = "m20-comparison-v1"
LIFECYCLE_VERSION = "m20-lifecycle-v1"
CERTIFICATION_VERSION = "m20-certification-v1"
BASELINE = "btas-regime-v2"
LABELS = "bullish,bearish,sideways,high_volatility,uncertain"


def record_dataset(session: Session, operator: str, recorded_at: datetime) -> RegimeDataset:
    """Store the rejected window from the first stored block through the analytics checkpoint."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeDataset).where(RegimeDataset.rule_version == RULE_VERSION))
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
    regimes = int(session.scalar(select(func.count()).select_from(MarketRegime)) or 0)
    fingerprint = _fingerprint(int(start), finish, gap, regimes, dataset.rejection, dataset.checksum)
    row = RegimeDataset(
        rule_version=RULE_VERSION,
        research_dataset_id=dataset.id,
        status="rejected",
        from_block=int(start),
        to_block=finish,
        gap_blocks=gap,
        regime_rows=regimes,
        filled_labels=0,
        filled_returns=0,
        regime_label=None,
        return_rao=None,
        fingerprint=fingerprint,
        evidence=(
            f"from {int(start)} to {finish}; rejection {dataset.rejection}; gap of {gap} blocks; "
            f"regime rows {regimes}; filled labels 0; filled returns 0; fingerprint {fingerprint}"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def _fingerprint(start: int, finish: int, gap: int, regimes: int, rejection: str, research_checksum: str) -> str:
    payload = {
        "filled_labels": 0,
        "filled_returns": 0,
        "from_block": start,
        "gap_blocks": gap,
        "regime_label": None,
        "regime_rows": regimes,
        "rejection": rejection,
        "research_checksum": research_checksum,
        "return_rao": None,
        "rule_version": RULE_VERSION,
        "to_block": finish,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def record_taxonomy(session: Session, operator: str, recorded_at: datetime) -> RegimeTaxonomy:
    """Store the five existing labels as not_applied. No label is added."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeTaxonomy).where(RegimeTaxonomy.rule_version == TAXONOMY_VERSION))
    if existing is not None:
        return existing
    regimes = int(session.scalar(select(func.count()).select_from(MarketRegime)) or 0)
    row = RegimeTaxonomy(
        rule_version=TAXONOMY_VERSION,
        status="not_applied",
        labels=LABELS,
        regime_rows=regimes,
        mutually_exclusive=True,
        added_labels=0,
        evidence=(
            f"labels {LABELS}; regime rows {regimes}; first matching rule wins; "
            "uncertain is the insufficient-data state; "
            "liquidity deterioration, correlation instability, and a systemic TAO shock are not stored labels"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_classification(session: Session, operator: str, recorded_at: datetime) -> RegimeClassification:
    """Store not_applied. The rule baseline has no stored row, and confidence stays empty."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(RegimeClassification).where(RegimeClassification.rule_version == CLASSIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    regimes = int(session.scalar(select(func.count()).select_from(MarketRegime)) or 0)
    row = RegimeClassification(
        rule_version=CLASSIFICATION_VERSION,
        status="not_applied",
        baseline=BASELINE,
        regime_rows=regimes,
        confidence=None,
        clustering_specified=False,
        hidden_markov_specified=False,
        evidence=(
            f"baseline {BASELINE}; regime rows {regimes}; confidence empty; "
            "clustering unspecified; hidden Markov model unspecified"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_transition(session: Session, operator: str, recorded_at: datetime) -> RegimeTransition:
    """Store not_observed. No probability and no hysteresis length are chosen."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeTransition).where(RegimeTransition.rule_version == TRANSITION_VERSION))
    if existing is not None:
        return existing
    regimes = int(session.scalar(select(func.count()).select_from(MarketRegime)) or 0)
    if regimes != 0:
        raise ConfigError("regimes")
    row = RegimeTransition(
        rule_version=TRANSITION_VERSION,
        state="not_observed",
        regime_rows=regimes,
        change_points=0,
        transition_probability=None,
        false_alarms=None,
        hysteresis=None,
        evidence=(
            f"regime rows {regimes}; change points 0; transition probability empty; "
            "false alarms empty; no hysteresis length was chosen"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_forecast(session: Session, operator: str, recorded_at: datetime) -> RegimeForecast:
    """Store NOT_EVALUATED. No horizon is chosen, and an in-sample label is not forecast skill."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeForecast).where(RegimeForecast.rule_version == FORECAST_VERSION))
    if existing is not None:
        return existing
    regimes = int(session.scalar(select(func.count()).select_from(MarketRegime)) or 0)
    row = RegimeForecast(
        rule_version=FORECAST_VERSION,
        status="NOT_EVALUATED",
        regime_rows=regimes,
        horizon=None,
        probability=None,
        in_sample_is_skill=False,
        evidence=(
            f"regime rows {regimes}; horizon empty; probability empty; "
            "an in-sample label is not forecast skill"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_suitability(session: Session, operator: str, observed_at: datetime) -> RegimeSuitability:
    """Store INSUFFICIENT_DATA. An empty ledger has no regime return, and run 82 is not copied."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeSuitability).where(RegimeSuitability.rule_version == SUITABILITY_VERSION))
    if existing is not None:
        return existing
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    journal = int(session.scalar(select(func.count()).select_from(PaperEntry)) or 0)
    if accounts != 0 or journal != 0:
        raise ConfigError("journal")
    report = measure(())
    if report.net_pnl_tao_rao is not None or report.max_drawdown_tao_rao is not None or report.volatility is not None:
        raise ConfigError("suitability")
    row = RegimeSuitability(
        rule_version=SUITABILITY_VERSION,
        status="INSUFFICIENT_DATA",
        paper_accounts=accounts,
        journal_entries=journal,
        net_pnl_rao=None,
        drawdown_rao=None,
        volatility=None,
        copied_run_id=None,
        evidence=(
            f"paper accounts {accounts}; journal {journal}; net P&L empty; drawdown empty; "
            "volatility empty; run 82 is not a return by regime"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_predictive_risk(session: Session, operator: str, observed_at: datetime) -> RegimePredictiveRisk:
    """Store NOT_EVALUATED. No conditional risk number is chosen, and BTRS is not bypassed."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimePredictiveRisk).where(RegimePredictiveRisk.rule_version == PREDICTIVE_VERSION))
    if existing is not None:
        return existing
    stored = int(
        session.scalar(select(func.count()).select_from(TailRiskEstimate).where(TailRiskEstimate.var_rao.is_not(None)))
        or 0
    )
    correlations = int(session.scalar(select(func.count()).select_from(SubnetCorrelation)) or 0)
    approvals = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    row = RegimePredictiveRisk(
        rule_version=PREDICTIVE_VERSION,
        status="NOT_EVALUATED",
        stored_var_rows=stored,
        correlation_rows=correlations,
        approving_decisions=approvals,
        conditional_volatility=None,
        liquidity_probability=None,
        correlation_stress=None,
        btrs_bypass=False,
        evidence=(
            f"stored VaR rows {stored}; conditional volatility empty; liquidity deterioration probability empty; "
            f"correlation rows {correlations}; correlation stress empty; approving decisions {approvals}; "
            "this reading does not bypass BTRS"
        ),
        operator=operator.strip(),
        observed_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = int(
        session.scalar(select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")) or 0
    )
    if after != approvals:
        raise ConfigError("decision")
    return row


def record_adaptation(session: Session, operator: str, requested_at: datetime) -> RegimeAdaptation:
    """Store a refused adaptation. Governance is absent and exposure is not increased."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeAdaptation).where(RegimeAdaptation.rule_version == ADAPTATION_VERSION))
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
        raise ConfigError("adaptation")
    absence = "absent" if not present else "present"
    row = RegimeAdaptation(
        rule_version=ADAPTATION_VERSION,
        state="refused",
        governance_present=present,
        activated=False,
        exposure_increased=False,
        exposure_rao=None,
        evidence=(
            f"btbs.governance_versions is {absence}; reactivate raises approval; "
            "exposure was not increased; no strategy was activated"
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


def record_walk(session: Session, operator: str, recorded_at: datetime) -> RegimeWalk:
    """Store not_scored. The holdout is not searched and cross_subnet stays false."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeWalk).where(RegimeWalk.rule_version == WALK_VERSION))
    if existing is not None:
        return existing
    accepted = int(
        session.scalar(select(func.count()).select_from(ResearchDataset).where(ResearchDataset.status == "accepted"))
        or 0
    )
    folds = session.scalars(select(BacktestValidationFold)).all()
    pnl_rows = sum(1 for fold in folds if (fold.parameters or {}).get("test_pnl_tao_rao") is not None)
    row = RegimeWalk(
        rule_version=WALK_VERSION,
        state="not_scored",
        accepted_datasets=accepted,
        folds=len(folds),
        test_pnl_rows=pnl_rows,
        test_pnl_rao=None,
        cross_subnet=False,
        holdout_searched=False,
        evidence=(
            f"accepted datasets {accepted}; folds {len(folds)}; test P&L rows {pnl_rows}; "
            "holdout not searched; cross_subnet false"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_comparison(session: Session, operator: str, recorded_at: datetime) -> RegimeComparison:
    """Store not_compared. No paper account is opened and no challenger is promoted."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeComparison).where(RegimeComparison.rule_version == COMPARISON_VERSION))
    if existing is not None:
        return existing
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if accounts != 0:
        raise ConfigError("account")
    row = RegimeComparison(
        rule_version=COMPARISON_VERSION,
        state="not_compared",
        paper_accounts=accounts,
        challenger_promoted=False,
        paper_account_id=None,
        posted_rao=None,
        evidence=(
            f"paper accounts {accounts}; no challenger was promoted; no paper account was opened"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    if after != accounts:
        raise ConfigError("account")
    return row


def record_lifecycle(session: Session, operator: str, recorded_at: datetime) -> RegimeModelLifecycle:
    """Store not_registered. No model is retrained and no replacement is activated."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeModelLifecycle).where(RegimeModelLifecycle.rule_version == LIFECYCLE_VERSION))
    if existing is not None:
        return existing
    before = tuple((row.id, row.status) for row in session.scalars(select(Strategy).order_by(Strategy.id)))
    hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    code_status = "unverifiable" if not hashes or any(code_hash == "0" for code_hash in hashes) else "stored"
    row = RegimeModelLifecycle(
        rule_version=LIFECYCLE_VERSION,
        state="not_registered",
        version_rows=len(hashes),
        code_hash_status=code_status,
        retrained=False,
        replacement_activated=False,
        evidence=(
            f"strategy versions {len(hashes)}; code hash {code_status}; "
            "no model was retrained; no replacement was activated"
        ),
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after_hashes = tuple(session.scalars(select(StrategyVersion.code_hash).order_by(StrategyVersion.id)))
    after = tuple((item.id, item.status) for item in session.scalars(select(Strategy).order_by(Strategy.id)))
    if after_hashes != hashes or after != before or any(status == "VALIDATED" for _, status in after):
        raise ConfigError("strategy")
    return row


def record_certification(session: Session, operator: str, recorded_at: datetime) -> RegimeCertification:
    """Store the Mission 16 FAIL. No stored requirement state is changed to PASS."""
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(select(RegimeCertification).where(RegimeCertification.rule_version == CERTIFICATION_VERSION))
    if existing is not None:
        return existing
    prior = {row.id: row.state for row in session.scalars(select(CertificationResult))}
    present = session.scalar(select(func.to_regclass("btbs.governance_versions"))) is not None
    if present:
        raise ConfigError("governance")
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
    stored = RegimeCertification(
        rule_version=CERTIFICATION_VERSION,
        decision_id=decision.id,
        state="FAIL",
        governance_present=False,
        evidence=f"{decision.evidence}; btbs.governance_versions is absent",
        operator=operator.strip(),
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(stored)
    session.flush()
    if decision.state != "FAIL":
        raise ConfigError("certification")
    return stored
