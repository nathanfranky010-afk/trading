# MISSION 08 — BTPS: Bittensor Trading Paper System

## Role
Act as a senior quantitative trading systems engineer, Bittensor blockchain specialist, Python architect, PostgreSQL engineer, and trading simulation developer.

## Primary objective
Design and integrate the Bittensor Trading Paper System (BTPS) into the existing TAO ↔ Alpha trading research platform. BTPS must automatically consume validated BTSS trading signals, enforce BTRS risk decisions, simulate trades under realistic market conditions, and maintain a fully auditable virtual portfolio. **No real-money transactions are permitted.**

## Target architecture
BTIS (live blockchain data) → BTAS (market analytics) → BTSS (strategy signals) → BTRS (risk gateway) → BTPS (virtual wallet, simulated execution, portfolio accounting, monitoring and dashboard). Reuse verified BTBS historical simulation mathematics where applicable.

## Phase 01 — Architecture and readiness audit
Before writing code:
1. Inspect the complete BTIS, BTAS, BTSS, BTBS and BTRS implementations.
2. Review established architecture and development principles.
3. Verify operational readiness of each upstream system.
4. Inspect current signal schemas, checkpoints and timestamps.
5. Inspect risk decision contracts and policy versions.
6. Identify reusable BTBS simulation components.
7. Review existing PostgreSQL schemas, migrations and worker infrastructure.
8. Inspect the current research dashboard and API conventions.
9. Identify missing BTPS components and integration dependencies.
10. Produce a detailed audit and implementation proposal.

**Do not assume previous missions have been implemented merely because their specifications exist.**

## Phase 02 — Virtual wallet and portfolio accounting
After explicit approval:
1. Create isolated virtual trading accounts.
2. Support configurable initial TAO balances.
3. Maintain per-subnet Alpha balances.
4. Track reserved and available balances.
5. Prevent negative balances.
6. Record all simulated deposits, withdrawals and swaps.
7. Use appropriate fixed-point or decimal arithmetic.
8. Calculate realized and unrealized PnL.
9. Track fees and simulated execution costs.
10. Reconcile wallet balances with the transaction ledger.

Use immutable accounting records and deterministic replay where appropriate.

## Phase 03 — Signal and risk integration
1. Consume only validated BTSS signals.
2. Validate strategy version, subnet, timestamp and source checkpoint.
3. Reject stale, duplicate or invalid signals.
4. Submit proposed trades to BTRS.
5. Enforce APPROVE, REDUCE and REJECT decisions.
6. Revalidate expired risk approvals.
7. Enforce maximum position and portfolio exposure limits.
8. Record the exact risk policy version.
9. Fail closed when required risk inputs are unavailable.
10. Never bypass BTRS to execute a simulated trade.

## Phase 04 — TAO ↔ Alpha swap simulation
Implement realistic paper execution based on verified Bittensor runtime behavior:
1. Support TAO → Alpha and Alpha → TAO swaps.
2. Use market state available at the simulated execution time.
3. Verify subnet pool mechanics against supported runtime versions.
4. Model transaction fees and price impact.
5. Account for slippage and liquidity constraints.
6. Reject trades exceeding configured execution limits.
7. Handle failed or unavailable market quotes.
8. Avoid using future blockchain state.
9. Record expected versus simulated execution prices.
10. Reuse validated BTBS execution mathematics where compatible.

Document all execution assumptions and differences from real blockchain transactions.

## Phase 05 — Automated paper trading
Implement a controlled paper-trading worker that:
1. Processes new eligible signals automatically.
2. Uses durable checkpoints.
3. Prevents duplicate processing.
4. Supports safe restart and recovery.
5. Uses idempotent order identifiers.
6. Tracks order state transitions.
7. Preserves ordering and timestamp correctness.
8. Handles delayed or missing blockchain data.
9. Supports pause, resume and emergency stop.
10. Never sends transactions to a blockchain network.

Ensure state transitions and accounting writes are transactionally consistent.

## Phase 06 — PostgreSQL persistence
Design or extend the database to support:
- Paper trading accounts
- Virtual wallet balances
- Simulated orders and fills
- Position history and portfolio snapshots
- Accounting ledger entries
- Risk decision and strategy signal references
- Worker checkpoints
- Operational alerts and audit logs

Use migrations, constraints and indexes consistent with the existing project.

## Phase 07 — Dashboard integration
Create or extend the BTPS research interface to display:
- Paper trading status and virtual portfolio equity
- Available TAO balance and Alpha holdings by subnet
- Open and closed positions
- Realized and unrealized PnL
- Simulated order history
- Risk approvals and rejections
- Strategy performance and equity/drawdown curves
- Transaction costs
- Worker health and checkpoint status

Distinguish simulated results from actual blockchain transactions throughout the interface. Never use illustrative values as live results.

## Phase 08 — Testing and validation
Implement tests covering:
- Wallet accounting and insufficient-balance rejection
- Duplicate signal prevention
- Risk decision enforcement and expiry
- Swap mathematics, slippage and transaction costs
- Position valuation and realized/unrealized PnL
- Database transaction integrity
- Worker restart recovery
- Historical replay consistency
- Missing and stale data
- Runtime incompatibility
- Emergency stop behavior
- API/dashboard integration and existing regression tests

Test explicitly that paper-trading code cannot invoke live signing or transaction-submission paths.

## Strict development requirements
- Preserve established BTIS/BTAS/BTSS/BTBS/BTRS architecture.
- Reuse validated components instead of duplicating them.
- Never fabricate market prices, signals, trades or portfolio results.
- Do not weaken data readiness requirements or bypass risk controls.
- Do not modify production databases without approval.
- Do not install or activate production services without approval.
- Keep `execution_enabled=false`.
- Do not request or store real wallet private keys.
- Do not sign or broadcast blockchain transactions.
- Do not enable real-money trading.
- Do not weaken existing tests to force success.

## Mission acceptance criteria
- [ ] All upstream systems pass readiness checks.
- [ ] Paper trading is isolated from real wallets and signing.
- [ ] Every simulated trade is linked to a validated BTSS signal.
- [ ] Every trade enforces a valid BTRS risk decision.
- [ ] Swap simulation uses verified runtime-specific mechanics.
- [ ] Virtual balances and accounting ledger reconcile.
- [ ] Worker restarts do not create duplicate orders.
- [ ] Stale or missing data causes safe rejection or pause.
- [ ] Dashboard distinguishes simulations from real trades.
- [ ] Integration and regression tests pass.
- [ ] `execution_enabled` remains false.

## Initial Cursor instruction — Begin with Phase 01 only
Provide:
1. Current system readiness assessment.
2. Existing BTPS functionality inventory.
3. Missing integration dependencies.
4. Root causes of operational blockers.
5. Proposed BTPS architecture.
6. Affected files and database changes.
7. Mathematical execution and accounting methods.
8. Development phases and dependencies.
9. Measurable acceptance criteria.
10. Testing and safety verification plan.

**Do not implement changes until I explicitly approve the proposed architecture.**

## Next mission
Mission 09 — BTES: Trading Execution System Readiness and Safety Architecture. Initially focus on architecture, security, wallet isolation, operational controls and safety validation, not activation of real-money trading.
