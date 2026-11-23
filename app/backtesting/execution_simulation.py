"""Record execution-simulation readings. A stored quote is not a certified swap. A zero impact is not an impact."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.certification import signing_offenders
from app.core.errors import ConfigError
from app.database.models import (
    Block,
    DataQualityIssue,
    LiquidityEstimate,
    MarketRegime,
    SubnetPoolSnapshot,
    TradingFeature,
)
from app.database.models.btbs import (
    BacktestRun,
    DataCertification,
    SimulationAssurance,
    SimulationBacktest,
    SimulationCapacity,
    SimulationCertification,
    SimulationContract,
    SimulationFee,
    SimulationImpact,
    SimulationLatency,
    SimulationPaper,
    SimulationReplay,
    SimulationRobustness,
    SimulationStress,
    SimulationSwap,
)
from app.database.models.btps import PaperAccount, PaperFill, PaperOrder
from app.database.models.btrs import RiskDecision, RiskPolicy
from app.database.models.btss import Strategy

CONTRACT_VERSION = "m32-contract-v1"
SWAP_VERSION = "m32-swap-v1"
IMPACT_VERSION = "m32-impact-v1"
FEE_VERSION = "m32-fee-v1"
LATENCY_VERSION = "m32-latency-v1"
REPLAY_VERSION = "m32-replay-v1"
BACKTEST_VERSION = "m32-backtest-v1"
PAPER_VERSION = "m32-paper-v1"
ROBUSTNESS_VERSION = "m32-robustness-v1"
CAPACITY_VERSION = "m32-capacity-v1"
CERTIFICATION_VERSION = "m32-certification-v1"
STRESS_VERSION = "m32-stress-v1"
ASSURANCE_VERSION = "m32-assurance-v1"
SCOPE = "research database"
OBSERVED_FEE_RATE = 33


def _operator(operator: str) -> str:
    if not operator.strip():
        raise ConfigError("operator")
    return operator.strip()


def _guard(session: Session) -> None:
    accounts = int(session.scalar(select(func.count()).select_from(PaperAccount)) or 0)
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    if accounts != 0 or validated != 0:
        raise ConfigError("simulation")


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _evidence(text: str) -> str:
    if "://" in text or "CERTIFIED" in text:
        raise ConfigError("evidence")
    return text


def _gap(session: Session) -> tuple[int, int]:
    blocks = tuple(session.scalars(select(Block.block_number).order_by(Block.block_number)))
    gaps = [(left, right - left - 1) for left, right in zip(blocks, blocks[1:]) if right - left > 1]
    if len(gaps) != 1:
        raise ConfigError("gap")
    return gaps[0]


def _quotes(session: Session) -> int:
    return _count(session, LiquidityEstimate)


def record_simulation_contract(session: Session, operator: str, recorded_at: datetime) -> SimulationContract:
    """Store uncontracted. No fingerprint, seed, or assumption is written."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationContract).where(SimulationContract.rule_version == CONTRACT_VERSION))
    if existing is not None:
        return existing
    _guard(session)
    row = SimulationContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        scope=SCOPE,
        policy_version=None,
        fingerprint=None,
        seed=None,
        assumption=None,
        evidence=_evidence("scope is the research database; no model fingerprint, seed, or assumption is stored"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_swap_reading(session: Session, operator: str, recorded_at: datetime) -> SimulationSwap:
    """Store NOT_EVALUATED. The local curve is not executed and reserves are not priced."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationSwap).where(SimulationSwap.rule_version == SWAP_VERSION))
    if existing is not None:
        return existing
    contract = record_simulation_contract(session, operator, recorded_at)
    quotes = _quotes(session)
    blocks = tuple(session.scalars(select(LiquidityEstimate.block_number).distinct()))
    if contract.state != "uncontracted" or quotes <= 0 or len(blocks) <= 0:
        raise ConfigError("swap")
    row = SimulationSwap(
        rule_version=SWAP_VERSION,
        state="NOT_EVALUATED",
        quote_rows=quotes,
        quote_blocks=len(blocks),
        local_curve_executed=False,
        reserves_priced=False,
        evidence=_evidence(
            f"quote rows {quotes}; quote blocks {len(blocks)}; local curve was not executed; "
            "reserves were not priced; stored quotes do not certify a swap model"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_impact_reading(session: Session, operator: str, recorded_at: datetime) -> SimulationImpact:
    """Store FAIL. A stored impact of zero is counted and is not rewritten."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationImpact).where(SimulationImpact.rule_version == IMPACT_VERSION))
    if existing is not None:
        return existing
    swap = record_swap_reading(session, operator, recorded_at)
    zeros = int(
        session.scalar(
            select(func.count()).select_from(LiquidityEstimate).where(LiquidityEstimate.price_impact == 0)
        )
        or 0
    )
    nulls = int(
        session.scalar(
            select(func.count()).select_from(LiquidityEstimate).where(LiquidityEstimate.price_impact.is_(None))
        )
        or 0
    )
    nonzero = int(
        session.scalar(
            select(func.count())
            .select_from(LiquidityEstimate)
            .where(LiquidityEstimate.price_impact.is_not(None), LiquidityEstimate.price_impact != 0)
        )
        or 0
    )
    if swap.state != "NOT_EVALUATED" or swap.reserves_priced or zeros + nulls + nonzero != swap.quote_rows:
        raise ConfigError("impact")
    if zeros <= 0 or nulls <= 0 or nonzero != 0:
        raise ConfigError("impact")
    row = SimulationImpact(
        rule_version=IMPACT_VERSION,
        state="FAIL",
        zero_impacts=zeros,
        null_impacts=nulls,
        nonzero_impacts=0,
        evidence=_evidence(
            f"zero impacts {zeros}; null impacts {nulls}; nonzero impacts 0; a stored zero is not an impact"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_fee_reading(session: Session, operator: str, recorded_at: datetime) -> SimulationFee:
    """Store FAIL. The stored fee rate is counted and no event is reclassified."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationFee).where(SimulationFee.rule_version == FEE_VERSION))
    if existing is not None:
        return existing
    impact = record_impact_reading(session, operator, recorded_at)
    nulls = int(
        session.scalar(
            select(func.count()).select_from(SubnetPoolSnapshot).where(SubnetPoolSnapshot.fee_rate.is_(None))
        )
        or 0
    )
    rates = tuple(session.scalars(select(SubnetPoolSnapshot.fee_rate).distinct()))
    issues = int(
        session.scalar(
            select(func.count())
            .select_from(DataQualityIssue)
            .where(DataQualityIssue.issue_code == "fee_identity", DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    if impact.state != "FAIL" or nulls != 0 or rates != (OBSERVED_FEE_RATE,) or issues <= 0:
        raise ConfigError("fee")
    row = SimulationFee(
        rule_version=FEE_VERSION,
        state="FAIL",
        null_fee_rates=0,
        observed_fee_rate=OBSERVED_FEE_RATE,
        fee_identity_issues=issues,
        evidence=_evidence(
            f"null fee rates 0; observed fee rate {OBSERVED_FEE_RATE}; fee identity issues {issues}; no fee was invented"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_latency_reading(session: Session, operator: str, recorded_at: datetime) -> SimulationLatency:
    """Store NOT_EVALUATED. No inclusion time and no seed are written."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationLatency).where(SimulationLatency.rule_version == LATENCY_VERSION))
    if existing is not None:
        return existing
    fee = record_fee_reading(session, operator, recorded_at)
    if fee.state != "FAIL":
        raise ConfigError("latency")
    row = SimulationLatency(
        rule_version=LATENCY_VERSION,
        state="NOT_EVALUATED",
        latency=None,
        inclusion_rows=0,
        seed=None,
        evidence=_evidence("not measured; inclusion rows 0; seed empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_replay_reading(session: Session, operator: str, recorded_at: datetime) -> SimulationReplay:
    """Store FAIL. The measured hole stays visible and no replay is executed."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationReplay).where(SimulationReplay.rule_version == REPLAY_VERSION))
    if existing is not None:
        return existing
    latency = record_latency_reading(session, operator, recorded_at)
    after_block, missing = _gap(session)
    certified = int(
        session.scalar(
            select(func.count()).select_from(DataCertification).where(DataCertification.certified.is_(True))
        )
        or 0
    )
    features = _count(session, TradingFeature)
    if latency.state != "NOT_EVALUATED" or latency.latency is not None or missing <= 0 or certified != 0 or features != 0:
        raise ConfigError("replay")
    row = SimulationReplay(
        rule_version=REPLAY_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        dataset_certified=False,
        feature_rows=0,
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; dataset certified false; feature rows 0"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_backtest_execution(session: Session, operator: str, recorded_at: datetime) -> SimulationBacktest:
    """Store NOT_EVALUATED. Stored runs stay research rows and are not rerun."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationBacktest).where(SimulationBacktest.rule_version == BACKTEST_VERSION))
    if existing is not None:
        return existing
    replay = record_replay_reading(session, operator, recorded_at)
    runs = tuple(session.scalars(select(BacktestRun)))
    completed = tuple(row for row in runs if row.status == "completed")
    claims = sum(1 for row in runs if row.execution_enabled)
    performance = sum(1 for row in runs if row.result_is_performance)
    if replay.state != "FAIL" or len(runs) != len(completed) or not completed or claims != 0 or performance != 0:
        raise ConfigError("backtest")
    row = SimulationBacktest(
        rule_version=BACKTEST_VERSION,
        state="NOT_EVALUATED",
        completed_runs=len(completed),
        execution_claims=0,
        performance_claims=0,
        evidence=_evidence(
            f"completed runs {len(completed)}; execution enabled false; result is performance false"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_paper_consistency(session: Session, operator: str, recorded_at: datetime) -> SimulationPaper:
    """Store not_authorized. No paper account is opened."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationPaper).where(SimulationPaper.rule_version == PAPER_VERSION))
    if existing is not None:
        return existing
    backtest = record_backtest_execution(session, operator, recorded_at)
    accounts = _count(session, PaperAccount)
    orders = _count(session, PaperOrder)
    fills = _count(session, PaperFill)
    if backtest.state != "NOT_EVALUATED" or accounts != 0 or orders != 0 or fills != 0:
        raise ConfigError("paper")
    row = SimulationPaper(
        rule_version=PAPER_VERSION,
        state="not_authorized",
        paper_accounts=0,
        paper_orders=0,
        paper_fills=0,
        evidence=_evidence("paper accounts 0; paper orders 0; paper fills 0; no account was opened"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_robustness_reading(session: Session, operator: str, recorded_at: datetime) -> SimulationRobustness:
    """Store NOT_EVALUATED. No regime series is invented and no reshuffle is run."""
    name = _operator(operator)
    existing = session.scalar(
        select(SimulationRobustness).where(SimulationRobustness.rule_version == ROBUSTNESS_VERSION)
    )
    if existing is not None:
        return existing
    paper = record_paper_consistency(session, operator, recorded_at)
    regimes = _count(session, MarketRegime)
    if paper.state != "not_authorized" or regimes != 0:
        raise ConfigError("robustness")
    row = SimulationRobustness(
        rule_version=ROBUSTNESS_VERSION,
        state="NOT_EVALUATED",
        regime_rows=0,
        draws_run=0,
        evidence=_evidence("regimes 0; draws run 0; no reshuffle was run"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_capacity_reading(session: Session, operator: str, recorded_at: datetime) -> SimulationCapacity:
    """Store not_authorized. Risk evaluation is not called."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationCapacity).where(SimulationCapacity.rule_version == CAPACITY_VERSION))
    if existing is not None:
        return existing
    robustness = record_robustness_reading(session, operator, recorded_at)
    policies = _count(session, RiskPolicy)
    decisions = _count(session, RiskDecision)
    if robustness.state != "NOT_EVALUATED" or robustness.draws_run != 0 or policies != 0 or decisions != 0:
        raise ConfigError("capacity")
    row = SimulationCapacity(
        rule_version=CAPACITY_VERSION,
        state="not_authorized",
        risk_policies=0,
        risk_decisions=0,
        evidence=_evidence("risk policies 0; risk decisions 0; this reading does not override risk"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_model_certification(session: Session, operator: str, recorded_at: datetime) -> SimulationCertification:
    """Store not_authorized. A failed impact and a failed replay are not a strategy certificate."""
    name = _operator(operator)
    existing = session.scalar(
        select(SimulationCertification).where(SimulationCertification.rule_version == CERTIFICATION_VERSION)
    )
    if existing is not None:
        return existing
    capacity = record_capacity_reading(session, operator, recorded_at)
    impact = session.scalar(select(SimulationImpact).where(SimulationImpact.rule_version == IMPACT_VERSION))
    replay = session.scalar(select(SimulationReplay).where(SimulationReplay.rule_version == REPLAY_VERSION))
    if (
        capacity.state != "not_authorized"
        or impact is None
        or replay is None
        or impact.state != "FAIL"
        or replay.state != "FAIL"
        or impact.nonzero_impacts != 0
        or replay.dataset_certified
    ):
        raise ConfigError("certification")
    row = SimulationCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "impact is FAIL; replay is FAIL; reviewers 0; certified false; this reading does not certify a strategy"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_execution_stress(session: Session, operator: str, recorded_at: datetime) -> SimulationStress:
    """Store not_run. A clear signing scan does not change a quote."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationStress).where(SimulationStress.rule_version == STRESS_VERSION))
    if existing is not None:
        return existing
    certification = record_model_certification(session, operator, recorded_at)
    before = _quotes(session)
    offenders = signing_offenders()
    if certification.state != "not_authorized" or certification.certified or before <= 0 or offenders:
        raise ConfigError("stress")
    row = SimulationStress(
        rule_version=STRESS_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        rows_changed=0,
        evidence=_evidence("signing scan clear; no quote was changed; a clear scan is not an execution stress test"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    if _quotes(session) != before:
        raise ConfigError("stress")
    return row


def record_execution_assurance(session: Session, operator: str, recorded_at: datetime) -> SimulationAssurance:
    """Store not_authorized. The strategy is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(select(SimulationAssurance).where(SimulationAssurance.rule_version == ASSURANCE_VERSION))
    if existing is not None:
        return existing
    stress = record_execution_stress(session, operator, recorded_at)
    if stress.state != "not_run" or stress.injection_run or stress.rows_changed != 0:
        raise ConfigError("assurance")
    row = SimulationAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not certify a strategy "
            "and does not authorize live trading"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row
