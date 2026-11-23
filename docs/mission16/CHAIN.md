# Mission 16 chain integrity

`certify_chain` in `app/backtesting/certification.py` reads the stored blocks and writes two rows at `m16-chain-v1`. It does not insert a block, and it does not change job 109. `execution_enabled` stays false.

Continuity is `FAIL`. The stored chain has one gap after block 9,543,713. The archive job cursor is 9,543,714 and the job is paused. The registry row at `m16-cert-v1` stays `NOT_EVALUATED`. A second call returns the same failure.

Runtime compatibility is `FAIL`. The stored spec versions are 491, 492, and 493, and none is outside that set. One upgrade row reaches spec 492 at block 9,542,322. No upgrade row reaches spec 493. Blocks 9,549,410 through 9,549,412 remain labeled 493.

`tests/test_mission16_chain.py` passed and rolled the certification rows back. The schema head stays `0037_certification_requirements`.
