"""Execution models keyed by network, spec, operation, and block range."""

from __future__ import annotations

from app.backtesting.execution.spec491 import ObservedSwap, Spec491StakeModel, SwapSettlement

_MODELS = (Spec491StakeModel(),)


def resolve(request: ObservedSwap) -> Spec491StakeModel | None:
    """Return the model that covers this request, or None when none does."""
    for model in _MODELS:
        if request.network != model.network or request.spec_version != model.spec_version:
            continue
        if request.operation not in model.operations:
            continue
        if request.block_number < model.start_block:
            continue
        if model.end_block is not None and request.block_number > model.end_block:
            continue
        return model
    return None


def settle(request: ObservedSwap) -> SwapSettlement:
    model = resolve(request)
    if model is None:
        return Spec491StakeModel().settle(request)
    return model.settle(request)
