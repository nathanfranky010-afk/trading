"""Operator review before a paper account. A failed check opens nothing, and nothing is signed."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting.execution.runtime_quote import MODEL_VERSION
from app.core.errors import ConfigError
from app.database.models.btbs import (
    BacktestRun,
    BacktestValidationFold,
    ResearchApproval,
    ResearchComparison,
    ResearchDataset,
    ResearchHypothesis,
)
from app.database.models.btrs import RiskDecision
from app.paper.account import AccountSnapshot, open_account, snapshot
from app.strategy.baselines import BuyAndHold, HoldTao
from app.strategy.momentum import MomentumStrategy

_RULES = {"hold_tao": HoldTao, "buy_and_hold": BuyAndHold, "momentum": MomentumStrategy}


def review(
    session: Session,
    dataset: ResearchDataset,
    hypothesis: ResearchHypothesis,
    operator: str,
    observed_at: datetime,
) -> ResearchApproval:
    """Store the eight checks. A refusal does not open a paper account."""
    if dataset.status != "accepted":
        raise ConfigError("rejected dataset")
    if hypothesis.dataset_id != dataset.id:
        raise ConfigError("hypothesis dataset")
    if hypothesis.state != "ready":
        raise ConfigError("blocked hypothesis")
    if not operator.strip():
        raise ConfigError("operator")
    existing = session.scalar(
        select(ResearchApproval).where(
            ResearchApproval.dataset_id == dataset.id,
            ResearchApproval.hypothesis_name == hypothesis.name,
        )
    )
    if existing is not None:
        return existing
    checks = _checks(session, dataset, hypothesis)
    state = "approved" if all(item["passed"] for item in checks) else "refused"
    row = ResearchApproval(
        dataset_id=dataset.id,
        hypothesis_name=hypothesis.name,
        operator=operator.strip(),
        state=state,
        checks=checks,
        paper_account_id=None,
        decided_at=observed_at,
        execution_enabled=False,
        result_is_performance=False,
    )
    session.add(row)
    session.flush()
    return row


def promote(session: Session, approval: ResearchApproval, opened_at: datetime) -> AccountSnapshot:
    """Open one paper account for an approved review. A refusal writes no account."""
    if approval.state != "approved" or approval.execution_enabled:
        raise ConfigError("approval")
    if approval.paper_account_id is not None:
        return snapshot(session, approval.paper_account_id)
    comparison = session.scalar(
        select(ResearchComparison).where(ResearchComparison.dataset_id == approval.dataset_id)
    )
    if comparison is None:
        raise ConfigError("approval")
    account = open_account(
        session,
        f"paper:{approval.hypothesis_name}:{approval.dataset_id}",
        int(comparison.initial_capital_rao),
        opened_at,
    )
    if account.execution_enabled:
        raise ConfigError("approval")
    approval.paper_account_id = account.account_id
    session.flush()
    return account


def _checks(session: Session, dataset: ResearchDataset, hypothesis: ResearchHypothesis) -> list[dict[str, object]]:
    blocks = dataset.coverage.get("blocks", {})
    historical = (
        dataset.status == "accepted"
        and blocks.get("gap") == 0
        and dataset.checkpoint_block == dataset.to_block
    )
    rule = _RULES.get(hypothesis.name)
    math_ok = rule is not None and rule().validate_config({}) == hypothesis.config_hash
    folds = _folds(session, hypothesis.name)
    observed_pnl = [fold for fold in folds if fold.parameters.get("test_pnl_tao_rao") is not None]
    comparison = session.scalar(select(ResearchComparison).where(ResearchComparison.dataset_id == dataset.id))
    cost_ok = (
        comparison is not None
        and comparison.fee_rate is not None
        and comparison.execution_model == MODEL_VERSION
    )
    approvals = int(
        session.scalar(
            select(func.count()).select_from(RiskDecision).where(RiskDecision.verdict == "APPROVE")
        )
        or 0
    )
    stable = len(folds) >= 2 and len({(fold.parameters.get("ema_fast"), fold.parameters.get("ema_slow")) for fold in folds}) == 1
    return [
        _item("historical_data", historical, "accepted dataset with no block gap through the checkpoint" if historical else "dataset is not a complete checkpoint window"),
        _item("mathematical_correctness", math_ok, "config hash matches the stored rule" if math_ok else "config hash does not match the stored rule"),
        _item("out_of_sample", bool(observed_pnl), "a test segment stores a P&L" if observed_pnl else "no test P&L is stored"),
        _item("transaction_cost", cost_ok, "the comparison stores a fee rate" if cost_ok else "fee rate was not stored"),
        _item("btrs", approvals > 0, "an approving risk decision is stored" if approvals else "no approving risk decision is stored"),
        _item("reproducibility", bool(dataset.checksum and hypothesis.config_hash), "dataset checksum and config hash are stored"),
        _item("parameter_stability", stable, "folds share one parameter pair" if stable else "no stable fold pair is stored"),
        _item("cross_subnet", False, "no per-subnet result is stored"),
    ]


def _folds(session: Session, name: str) -> list[BacktestValidationFold]:
    run_ids = list(session.scalars(select(BacktestRun.id).where(BacktestRun.strategy == name)))
    if not run_ids:
        return []
    return list(session.scalars(select(BacktestValidationFold).where(BacktestValidationFold.run_id.in_(run_ids))))


def _item(name: str, passed: bool, evidence: str) -> dict[str, object]:
    return {"name": name, "passed": passed, "evidence": evidence}
