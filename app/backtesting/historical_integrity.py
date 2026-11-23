"""Record historical-data readings. A missing observation stays empty. A hole is not certified."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.backtesting.certification import signing_offenders
from app.config.loader import project_root
from app.core.errors import ConfigError
from app.database.models import (
    AlphaPriceHistory,
    Block,
    CollectionJob,
    DataQualityIssue,
    MarketAnomaly,
    SubnetLifecycle,
    SubnetMetadataHistory,
    SubnetPoolSnapshot,
    TaoPriceHistory,
    TechnicalIndicator,
    TradingFeature,
)
from app.database.models.btbs import (
    DataAssurance,
    DataCertification,
    DataChainCheck,
    DataContract,
    DataCorrection,
    DataCorruption,
    DataInvalidation,
    DataLineage,
    DataMarketCheck,
    DataQualityMetric,
    DataReconciliation,
    DataSubnetCheck,
    DataTemporalCheck,
    ResearchDataset,
)
from app.database.models.btps import PaperAccount
from app.database.models.btss import Strategy, StrategySignal, StrategyVersion

CONTRACT_VERSION = "m31-contract-v1"
CHAIN_VERSION = "m31-chain-v1"
MARKET_VERSION = "m31-market-v1"
SUBNET_VERSION = "m31-subnet-v1"
TEMPORAL_VERSION = "m31-temporal-v1"
RECONCILIATION_VERSION = "m31-reconciliation-v1"
CORRECTION_VERSION = "m31-correction-v1"
LINEAGE_VERSION = "m31-lineage-v1"
METRICS_VERSION = "m31-metrics-v1"
CERTIFICATION_VERSION = "m31-certification-v1"
INVALIDATION_VERSION = "m31-invalidation-v1"
CORRUPTION_VERSION = "m31-corruption-v1"
ASSURANCE_VERSION = "m31-assurance-v1"
JOB_ID = 109
SCOPE = "research database"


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
        raise ConfigError("data")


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


def _duplicate_hashes(session: Session) -> int:
    grouped = select(Block.block_hash).group_by(Block.block_hash).having(func.count() > 1).subquery()
    return int(session.scalar(select(func.count()).select_from(grouped)) or 0)


def _neighbor_mismatches(session: Session) -> int:
    previous = aliased(Block)
    return int(
        session.scalar(
            select(func.count())
            .select_from(Block)
            .join(previous, previous.block_number == Block.block_number - 1)
            .where(Block.parent_hash.is_distinct_from(previous.block_hash))
        )
        or 0
    )


def _genesis_absent() -> bool:
    root = project_root() / "app" / "blockchain"
    for path in root.rglob("*.py"):
        if "genesis" in path.read_text(encoding="utf-8"):
            return False
    return True


def _quarantined(session: Session, code: str) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(DataQualityIssue)
            .where(DataQualityIssue.issue_code == code, DataQualityIssue.status == "quarantined")
        )
        or 0
    )


def record_data_contract(session: Session, operator: str, recorded_at: datetime) -> DataContract:
    """Store uncontracted. No policy, threshold, or fingerprint is written."""
    name = _operator(operator)
    existing = session.scalar(select(DataContract).where(DataContract.rule_version == CONTRACT_VERSION))
    if existing is not None:
        return existing
    _guard(session)
    row = DataContract(
        rule_version=CONTRACT_VERSION,
        state="uncontracted",
        scope=SCOPE,
        policy_version=None,
        fingerprint=None,
        threshold=None,
        evidence=_evidence("scope is the research database; no quality policy, threshold, or fingerprint is stored"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_canonical_history(session: Session, operator: str, recorded_at: datetime) -> DataChainCheck:
    """Store FAIL. The measured hole stays visible and genesis is not checked."""
    name = _operator(operator)
    existing = session.scalar(select(DataChainCheck).where(DataChainCheck.rule_version == CHAIN_VERSION))
    if existing is not None:
        return existing
    contract = record_data_contract(session, operator, recorded_at)
    after_block, missing = _gap(session)
    duplicates = _duplicate_hashes(session)
    mismatches = _neighbor_mismatches(session)
    parent_nulls = int(
        session.scalar(select(func.count()).select_from(Block).where(Block.parent_hash.is_(None))) or 0
    )
    job = session.get(CollectionJob, JOB_ID)
    jobs = _count(session, CollectionJob)
    cursor = "" if job is None or job.cursor is None else str(job.cursor)
    if (
        contract.state != "uncontracted"
        or missing <= 0
        or duplicates != 0
        or mismatches != 0
        or parent_nulls != 0
        or not _genesis_absent()
        or jobs != 1
        or job is None
        or job.status != "paused"
        or not cursor
    ):
        raise ConfigError("chain")
    row = DataChainCheck(
        rule_version=CHAIN_VERSION,
        state="FAIL",
        gap_after_block=after_block,
        gap_blocks=missing,
        duplicate_hashes=0,
        neighbor_mismatches=0,
        parent_nulls=0,
        genesis_checked=False,
        job_id=JOB_ID,
        job_cursor=cursor,
        job_status="paused",
        evidence=_evidence(
            f"gap of {missing} blocks after {after_block}; duplicate hashes 0; neighbor mismatches 0; "
            f"parent nulls 0; genesis was not checked; job {JOB_ID} stays paused at cursor {cursor}"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = session.get(CollectionJob, JOB_ID)
    if again is None or str(again.cursor) != cursor or again.status != "paused":
        raise ConfigError("job")
    return row


def record_market_integrity(session: Session, operator: str, recorded_at: datetime) -> DataMarketCheck:
    """Store NOT_EVALUATED. Empty price tables stay empty and no fee is repaired."""
    name = _operator(operator)
    existing = session.scalar(select(DataMarketCheck).where(DataMarketCheck.rule_version == MARKET_VERSION))
    if existing is not None:
        return existing
    chain = record_canonical_history(session, operator, recorded_at)
    null_spot = int(
        session.scalar(
            select(func.count()).select_from(SubnetPoolSnapshot).where(SubnetPoolSnapshot.spot_price_rao.is_(None))
        )
        or 0
    )
    null_tao = int(
        session.scalar(
            select(func.count()).select_from(SubnetPoolSnapshot).where(SubnetPoolSnapshot.tao_reserve_rao.is_(None))
        )
        or 0
    )
    null_alpha = int(
        session.scalar(
            select(func.count()).select_from(SubnetPoolSnapshot).where(SubnetPoolSnapshot.alpha_reserve_rao.is_(None))
        )
        or 0
    )
    alpha_rows = _count(session, AlphaPriceHistory)
    tao_rows = _count(session, TaoPriceHistory)
    fee_issues = _quarantined(session, "fee_identity")
    missing_prices = _quarantined(session, "missing_price")
    quarantined = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    anomalies = _count(session, MarketAnomaly)
    if (
        chain.state != "FAIL"
        or null_spot != 0
        or null_tao != 0
        or null_alpha != 0
        or alpha_rows != 0
        or tao_rows != 0
        or fee_issues <= 0
        or missing_prices <= 0
        or quarantined != fee_issues + missing_prices
    ):
        raise ConfigError("market")
    row = DataMarketCheck(
        rule_version=MARKET_VERSION,
        state="NOT_EVALUATED",
        pool_null_spot=0,
        pool_null_tao=0,
        pool_null_alpha=0,
        alpha_price_rows=0,
        tao_price_rows=0,
        fee_identity_issues=fee_issues,
        missing_price_issues=missing_prices,
        anomaly_rows=anomalies,
        evidence=_evidence(
            "pool null spot 0; pool null tao 0; pool null alpha 0; alpha price rows 0; tao price rows 0; "
            f"fee identity issues {fee_issues}; missing price issues {missing_prices}; no price was fabricated"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_subnet_identity(session: Session, operator: str, recorded_at: datetime) -> DataSubnetCheck:
    """Store NOT_EVALUATED. The single metadata block is not copied backward."""
    name = _operator(operator)
    existing = session.scalar(select(DataSubnetCheck).where(DataSubnetCheck.rule_version == SUBNET_VERSION))
    if existing is not None:
        return existing
    market = record_market_integrity(session, operator, recorded_at)
    lifecycles = _count(session, SubnetLifecycle)
    opened = int(
        session.scalar(
            select(func.count()).select_from(SubnetLifecycle).where(SubnetLifecycle.ended_block.is_(None))
        )
        or 0
    )
    alpha = int(
        session.scalar(
            select(func.count()).select_from(SubnetLifecycle).where(SubnetLifecycle.market_kind == "alpha_amm")
        )
        or 0
    )
    root = int(
        session.scalar(
            select(func.count()).select_from(SubnetLifecycle).where(SubnetLifecycle.market_kind == "root")
        )
        or 0
    )
    metadata_rows = _count(session, SubnetMetadataHistory)
    blocks = tuple(session.scalars(select(SubnetMetadataHistory.block_number).distinct()))
    if (
        market.state != "NOT_EVALUATED"
        or lifecycles <= 0
        or opened != lifecycles
        or alpha + root != lifecycles
        or metadata_rows <= 0
        or len(blocks) != 1
    ):
        raise ConfigError("subnet")
    metadata_block = int(blocks[0])
    row = DataSubnetCheck(
        rule_version=SUBNET_VERSION,
        state="NOT_EVALUATED",
        lifecycle_rows=lifecycles,
        open_lifecycles=opened,
        alpha_lifecycles=alpha,
        root_lifecycles=root,
        metadata_rows=metadata_rows,
        metadata_blocks=1,
        metadata_block=metadata_block,
        evidence=_evidence(
            f"lifecycles {lifecycles}; open lifecycles {opened}; alpha {alpha}; root {root}; "
            f"metadata rows {metadata_rows}; metadata is one block {metadata_block}"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_temporal_integrity(session: Session, operator: str, recorded_at: datetime) -> DataTemporalCheck:
    """Store NOT_EVALUATED. Monotonic block times are not a point-in-time certificate."""
    name = _operator(operator)
    existing = session.scalar(select(DataTemporalCheck).where(DataTemporalCheck.rule_version == TEMPORAL_VERSION))
    if existing is not None:
        return existing
    subnet = record_subnet_identity(session, operator, recorded_at)
    times = tuple(session.scalars(select(Block.block_time).order_by(Block.block_number)))
    reversals = sum(1 for left, right in zip(times, times[1:]) if right < left)
    early = int(
        session.scalar(select(func.count()).select_from(Block).where(Block.inserted_at < Block.block_time)) or 0
    )
    features = _count(session, TradingFeature)
    indicators = _count(session, TechnicalIndicator)
    if subnet.state != "NOT_EVALUATED" or reversals != 0 or early != 0 or features != 0 or indicators != 0:
        raise ConfigError("temporal")
    row = DataTemporalCheck(
        rule_version=TEMPORAL_VERSION,
        state="NOT_EVALUATED",
        time_reversals=0,
        inserts_before_block_time=0,
        feature_rows=0,
        indicator_rows=0,
        evidence=_evidence(
            "time reversals 0; inserts before block time 0; feature rows 0; indicator rows 0; availability is unused"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_reconciliation(session: Session, operator: str, recorded_at: datetime) -> DataReconciliation:
    """Store unverified. One collection path is not independent evidence."""
    name = _operator(operator)
    existing = session.scalar(
        select(DataReconciliation).where(DataReconciliation.rule_version == RECONCILIATION_VERSION)
    )
    if existing is not None:
        return existing
    temporal = record_temporal_integrity(session, operator, recorded_at)
    providers = int(session.scalar(select(func.count(func.distinct(TaoPriceHistory.provider)))) or 0)
    alpha_rows = _count(session, AlphaPriceHistory)
    if temporal.state != "NOT_EVALUATED" or providers != 0 or alpha_rows != 0:
        raise ConfigError("reconciliation")
    row = DataReconciliation(
        rule_version=RECONCILIATION_VERSION,
        state="unverified",
        provider_count=0,
        alpha_price_rows=0,
        independent_source=False,
        evidence=_evidence("provider count 0; alpha price rows 0; one collection path is not independent evidence"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_correction(session: Session, operator: str, recorded_at: datetime) -> DataCorrection:
    """Store not_authorized. Quarantined issues stay quarantined and rewind is not called."""
    name = _operator(operator)
    existing = session.scalar(select(DataCorrection).where(DataCorrection.rule_version == CORRECTION_VERSION))
    if existing is not None:
        return existing
    reconciliation = record_reconciliation(session, operator, recorded_at)
    quarantined = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    resolved = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status != "quarantined")
        )
        or 0
    )
    if reconciliation.state != "unverified" or reconciliation.independent_source or quarantined <= 0 or resolved != 0:
        raise ConfigError("correction")
    row = DataCorrection(
        rule_version=CORRECTION_VERSION,
        state="not_authorized",
        correction_written=False,
        rewind_called=False,
        quarantined_issues=quarantined,
        issues_resolved=0,
        evidence=_evidence(
            f"quarantined issues {quarantined}; resolved 0; no correction was written; rewind was not called"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    again = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    if again != quarantined:
        raise ConfigError("correction")
    return row


def record_lineage(session: Session, operator: str, recorded_at: datetime) -> DataLineage:
    """Store NOT_EVALUATED. Empty features and zero code hashes are not a fingerprint."""
    name = _operator(operator)
    existing = session.scalar(select(DataLineage).where(DataLineage.rule_version == LINEAGE_VERSION))
    if existing is not None:
        return existing
    correction = record_correction(session, operator, recorded_at)
    features = _count(session, TradingFeature)
    indicators = _count(session, TechnicalIndicator)
    datasets = _count(session, ResearchDataset)
    versions = _count(session, StrategyVersion)
    nonzero = int(
        session.scalar(
            select(func.count()).select_from(StrategyVersion).where(StrategyVersion.code_hash != "0")
        )
        or 0
    )
    if (
        correction.state != "not_authorized"
        or correction.correction_written
        or features != 0
        or indicators != 0
        or datasets != 0
        or versions <= 0
        or nonzero != 0
    ):
        raise ConfigError("lineage")
    row = DataLineage(
        rule_version=LINEAGE_VERSION,
        state="NOT_EVALUATED",
        feature_rows=0,
        indicator_rows=0,
        dataset_rows=0,
        version_rows=versions,
        nonzero_code_hashes=0,
        fingerprint=None,
        evidence=_evidence(
            f"feature rows 0; indicator rows 0; datasets 0; nonzero code hashes 0; "
            f"version rows {versions}; fingerprint empty"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_quality_metrics(session: Session, operator: str, recorded_at: datetime) -> DataQualityMetric:
    """Store FAIL. The hole and the quarantined issues stay unscored."""
    name = _operator(operator)
    existing = session.scalar(select(DataQualityMetric).where(DataQualityMetric.rule_version == METRICS_VERSION))
    if existing is not None:
        return existing
    lineage = record_lineage(session, operator, recorded_at)
    _after, missing = _gap(session)
    quarantined = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    if lineage.state != "NOT_EVALUATED" or lineage.fingerprint is not None or missing <= 0 or quarantined <= 0:
        raise ConfigError("metrics")
    row = DataQualityMetric(
        rule_version=METRICS_VERSION,
        state="FAIL",
        missing_blocks=missing,
        quarantined_issues=quarantined,
        quality_score=None,
        evidence=_evidence(f"missing blocks {missing}; quarantined issues {quarantined}; quality score empty"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_dataset_certification(session: Session, operator: str, recorded_at: datetime) -> DataCertification:
    """Store not_authorized. A failed metric is not a dataset certificate."""
    name = _operator(operator)
    existing = session.scalar(select(DataCertification).where(DataCertification.rule_version == CERTIFICATION_VERSION))
    if existing is not None:
        return existing
    metrics = record_quality_metrics(session, operator, recorded_at)
    if metrics.state != "FAIL" or metrics.quality_score is not None:
        raise ConfigError("certification")
    row = DataCertification(
        rule_version=CERTIFICATION_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        reviewer_count=0,
        expires_at=None,
        evidence=_evidence(
            "metrics are FAIL; reviewers 0; certified false; expiry empty; this reading does not certify the dataset"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_invalidation(session: Session, operator: str, recorded_at: datetime) -> DataInvalidation:
    """Store not_authorized. Signals and paper rows are not rewritten."""
    name = _operator(operator)
    existing = session.scalar(select(DataInvalidation).where(DataInvalidation.rule_version == INVALIDATION_VERSION))
    if existing is not None:
        return existing
    certification = record_dataset_certification(session, operator, recorded_at)
    accounts = _count(session, PaperAccount)
    validated = int(
        session.scalar(select(func.count()).select_from(Strategy).where(Strategy.status == "VALIDATED")) or 0
    )
    signals = _count(session, StrategySignal)
    unvalidated = int(
        session.scalar(
            select(func.count()).select_from(StrategySignal).where(StrategySignal.validation_status == "UNVALIDATED")
        )
        or 0
    )
    if (
        certification.state != "not_authorized"
        or certification.certified
        or accounts != 0
        or validated != 0
        or signals <= 0
        or unvalidated != signals
    ):
        raise ConfigError("invalidation")
    row = DataInvalidation(
        rule_version=INVALIDATION_VERSION,
        state="not_authorized",
        paper_accounts=0,
        validated_strategies=0,
        signal_rows=signals,
        unvalidated_signals=unvalidated,
        signals_rewritten=False,
        evidence=_evidence(
            f"paper accounts 0; validated strategies 0; unvalidated signals {signals}; no historical row was rewritten"
        ),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def record_corruption(session: Session, operator: str, recorded_at: datetime) -> DataCorruption:
    """Store not_run. A clear signing scan is not a corruption test."""
    name = _operator(operator)
    existing = session.scalar(select(DataCorruption).where(DataCorruption.rule_version == CORRUPTION_VERSION))
    if existing is not None:
        return existing
    invalidation = record_invalidation(session, operator, recorded_at)
    before = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    offenders = signing_offenders()
    if invalidation.state != "not_authorized" or invalidation.signals_rewritten or before <= 0 or offenders:
        raise ConfigError("corruption")
    row = DataCorruption(
        rule_version=CORRUPTION_VERSION,
        state="not_run",
        scan_clear=True,
        injection_run=False,
        stress_run=False,
        rows_deleted=0,
        evidence=_evidence("signing scan clear; no row was deleted; a clear scan is not a corruption test"),
        operator=name,
        recorded_at=recorded_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    after = int(
        session.scalar(
            select(func.count()).select_from(DataQualityIssue).where(DataQualityIssue.status == "quarantined")
        )
        or 0
    )
    if after != before:
        raise ConfigError("corruption")
    return row


def record_data_assurance(session: Session, operator: str, recorded_at: datetime) -> DataAssurance:
    """Store not_authorized. The dataset is not certified and live trading stays unauthorized."""
    name = _operator(operator)
    existing = session.scalar(select(DataAssurance).where(DataAssurance.rule_version == ASSURANCE_VERSION))
    if existing is not None:
        return existing
    corruption = record_corruption(session, operator, recorded_at)
    if corruption.state != "not_run" or corruption.injection_run or corruption.rows_deleted != 0:
        raise ConfigError("assurance")
    row = DataAssurance(
        rule_version=ASSURANCE_VERSION,
        state="not_authorized",
        scope=SCOPE,
        certified=False,
        authorizes_live=False,
        evidence=_evidence(
            "scope is the research database; certified false; this reading does not certify the dataset "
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
