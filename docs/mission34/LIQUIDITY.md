# Mission 34 liquidity

Cost drift is `m34-liquidity-v1` and `FAIL`. Quote rows are 6. Zero impacts are 5. Null impacts are 1. Nonzero impacts are 0. Fee-identity issues are 2,203. Latency stays empty. A stored zero is not cost drift.

The table is `btbs.adaptive_liquidity`, revision `0246_adaptive_liquidity`. `tests/test_mission34_liquidity.py` passed and rolled the row back. The six liquidity rows were not rewritten.
