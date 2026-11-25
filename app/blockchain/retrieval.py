"""Which pool reads stay on the runtime. Reserve maps are not a price and omit emissions."""

from __future__ import annotations

RUNTIME_POOL_READS = (
    "SubnetInfoRuntimeApi.get_all_dynamic_info",
    "SwapRuntimeApi.current_alpha_price_all",
    "Swap.FeeRate",
)


def pool_reads(historical: bool) -> tuple[str, ...]:
    """Historical and live blocks both keep the runtime calls.

    `SubnetTAO` and `SubnetAlphaIn` match `tao_in` and `alpha_in`. They do not
    match the runtime spot price, and they do not carry the emission fields.
    """
    del historical
    return RUNTIME_POOL_READS
