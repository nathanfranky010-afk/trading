"""Capital-flow aggregates."""

from app.analytics.capital_flows.compute import FORMULA_VERSION, classify_stake, flow_rows, store_flows

__all__ = ["FORMULA_VERSION", "classify_stake", "flow_rows", "store_flows"]
