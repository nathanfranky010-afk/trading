# Telegram whale campaigns: what the alerts predict

This offline study asks two different questions: **given that an alert for a known wallet and subnet has arrived, can its side or ticket size be predicted?** And **after seeing that alert, is there a delayed price response worth investigating?** The first is a test of behavior, not of investment returns. Neither reveals a wallet's private algorithm. This worker does not load service configuration, open a database, publish a signal or place a paper or live order.

## Run and inspect

From the BTIS environment, run:

```bash
python -m app.workers.whale_campaigns "/path/to/Telegram Desktop/result.json" --output whale-study.zip
unzip -p whale-study.zip report.json | python -m json.tool
```

The input is a Telegram Desktop **single-chat JSON export**. The default sender is the tracker bot's exported ID, not a display name; use `--sender-id` for a different source. A full-account export is rejected. The input is opened read-only and checksummed while streaming. The ZIP is published only when complete and cannot overwrite an earlier run. No Telegram token, database URL, RPC, private key or Internet connection is needed.

| ZIP member | Meaning |
| --- | --- |
| `report.json` | Source SHA-256, byte count, UTC import time, versions, policy, coverage, train/validation/test metrics and abstention counts |
| `alerts.jsonl` | Parsed source observations, including edited/excluded alerts; display amounts and distinct trade-average and pool prices; original message ID, sender, time, links normalized into roles, impact and flags |
| `other_messages.jsonl` | Source message ID or ordinal and reason for non-alert or malformed records. Original text stays in the checksum-identified input. |
| `features.jsonl` | Eligible alert decisions at the close of a Telegram publication second: market span, campaign, prior-only features, held-out conditional predictions. No future labels. |
| `profiles.jsonl` | Retrospective wallet, wallet/subnet and subnet aggregates. Not point-in-time model inputs. |
| `outcomes.jsonl` | Validation/test outcomes, lookup times and source IDs for delayed marks, or explicit reasons why marks and quote scenarios could not be scored |
| `chain_matches.jsonl` | Only with independent event input: matched receipt or explicit non-match/ambiguity. Separate from the historical feature stream. |

Join JSONL records by the manifest's channel ID and the message ID. Compare reports by source digest, policy and versions, not by ZIP bytes: import timestamps intentionally differ. Timestamp fields are UTC Unix seconds unless identified as ISO timestamps. All TAO, alpha, prices per whole alpha, balances and scenario costs are integers in their respective 10⁻⁹ units. Monetary values are not estimated from floating-point arithmetic. Missing is null, not zero. Log probabilities, errors, return ratios and confidence intervals are dimensionless statistics.

## From an alert to a campaign

1. Resolve account, optional validator and extrinsic from the full explorer links in rich text or entities, not shortened labels. Identify messages by channel + message ID. Identical retransmissions count once; conflicting payloads for one ID fail the import rather than choosing a revision silently. Count extrinsics separately. Several swaps can occur inside one extrinsic. Source-reported precision (including K/M/B units) is not chain precision.
2. Exclude edits whose original text is unavailable, forwards, other senders and unresolved wallet/extrinsic IDs from decisions. An edited text in the audit file is **not** treated as the original at publication. There is no local receipt timestamp: publication is the earliest assumed availability, not a measured delivery latency. For the supplied channel, coverage records the publication of the 5% threshold notice and the later 3% acknowledgement. These labels do not impose a filter: many observed alerts have smaller reported impacts. The sign of reported impact is not verified and is not used to trade.
3. Group by wallet, netuid and continuous case-normalized subnet-label span. Start a fresh span on a rename; reset on unknown, reserved or conflicting names. This intentionally loses coverage and is **not** proof of on-chain lifecycle identity. Batch equal publication seconds before updating history. Require advancing subnet blocks. Repeated wallet/netuid/side references to the same extrinsic cannot contribute twice; they do not retroactively erase the earlier record. Ambiguous simultaneous actions for a wallet/subnet produce no directional vote.
4. With elapsed time Δ from the last eligible wallet/subnet alert: a same-side alert with Δ ≤ 600 seconds continues the same campaign; Δ ≥ 86,400 seconds is a quiet return; an intervening side change is a direction change; other same-side arrivals start a new burst. First observation and restart after ambiguity are **left-censored**, not confirmed entries. A surviving campaign gets one ID even when it has many legs. These boundaries are assumptions, set with `--burst-seconds` and `--quiet-seconds`, not fitted whale parameters.
5. For observed buying/selling pressure, report each wallet's and subnet's trailing 24-hour signed displayed TAO, distinct participating wallets and share of observed gross turnover. Use only earlier publication seconds in the same span; withhold sums when coverage is too short or relevant ticket sizes are missing. A SELL followed closely by a BUY in another subnet can be a **rotation candidate**, never proof that the proceeds funded it. An opposite-side pair is not a completed round trip.

## Two behavioral baselines and two candidate models

The default fits use training before **2026-01-01 UTC**, validation until **2026-04-01 UTC**, and test thereafter. Both dates are configurable. The frozen comparison never learns from validation or test. A separate expanding comparison refits once on train + validation before scoring test. Point-in-time wallet and market history continues to advance in both. Selecting which of the reported models looks best after reading this archive is exploratory, not a new prospective test.

The basic estimator is a smoothed BUY frequency: **p = (B + k·p₀)/(N + k)**. The global baseline uses a symmetric one-BUY/one-SELL prior. The wallet/subnet baseline shrinks the wallet toward the population (k=20), then the wallet/market pair toward the wallet (k=10). The campaign model combines the pair baseline with a pooled rate for previous side and gap class, then shrinks the pair-specific lag count toward that average. Its tick variant refines the pooled rate by the sign of the last two strictly earlier pool marks (each adjacent gap at most six hours by default). Neither reads the target side, ticket size, impact or current quote when predicting direction.

The historical large-wallet cohort is the top 50 **by eligible training gross displayed TAO**, with deterministic ties. It is not ranked by wealth, inventory or profit. Ticket-size testing is separate: **given the side**, forecast the lower median of at least ten positive training tickets for that wallet/side and compare it against the pooled training-side median on identical held-out cases. Absolute log size error, zero-to-one accuracy and natural-log loss are reported with their denominators. Cohort size and mark freshness are configurable. Sparse conditional samples should not be read as a discovery of the tracker filter or the wallets' true order policy.

## Price marks, execution costs and optional chain receipts

The published mark study selects the *first* separately labelled pool-price observation in **[60, 900] seconds** after the alert for entry and **[3,600, 5,400] seconds** after the alert for exit. The trigger's average fill and its own pool mark cannot be entry quotes. No forward fill, stale substitute or search past an ambiguous first mark. Require advancing blocks, an unchanged label span and the same evaluation split. Report signed log move in basis points; also compare the unsigned BUY-minus-SELL mean moves within each subnet/span/UTC-day containing both directions, weighting each matched cell equally. The 95% interval resamples whole observed UTC weeks 999 times with a fixed seed; it does not correct feed-selection bias or model search. Many alerts do not have both marks. Neither a favorable mark nor a SELL label is an executable return.

For independent checks, use:

```bash
python -m app.workers.whale_campaigns result.json --chain-events finalized-swaps.jsonl \
  --quote-archive observed-quant-capture.json --output whale-study-with-evidence.zip
```

Either omit both optional inputs or supply events without quotes. Build event rows from a known **finalized Finney** source, using the same BTIS lifecycle registry as the quote archive. In the BTIS warehouse the swap is keyed by block and event index; use its blockchain event for the extrinsic index, the block for its hash/time, and the lifecycle for netuid. Do not manufacture receipts from Telegram links. The worker matches evidence supplied by the researcher; it does not independently attest the source's finality or exhaustiveness.

Each evidence line is a JSON object:

| Required fields | Contract |
| --- | --- |
| `schema_version`, `network`, `finalized`, `source_id` | `btis-finalized-swap-v1`, `finney`, true, immutable source locator |
| `block`, `block_hash`, `extrinsic_index`, `event_index` | Nonnegative indices and a lowercase 0x-prefixed 32-byte finalized hash |
| `block_time`, `available_at` | UTC Unix seconds; availability cannot precede block time |
| `wallet`, `netuid`, `lifecycle_id`, `side` | Full coldkey, positive netuid and lifecycle, BUY or SELL |
| Optional amounts | `tao_rao`, `alpha_rao` are unsigned integers when known. Optional `inventory_before_alpha_rao` and `inventory_after_alpha_rao` must be supplied together with `inventory_scope: coldkey_lifecycle_all_hotkeys`. |

Conflicting event IDs or finalized hashes fail closed. Matching requires a unique wallet/netuid/side swap in the cited extrinsic, not matching a rounded display amount. No matching receipt in a partial extract means **unverified**, not false. Only supplied all-hotkey inventory can distinguish `partial_sell` from `exit_to_zero` or `buy_from_zero`. Separate zero-balance snapshots do not establish an uninterrupted exit/re-entry interval; this worker does not promote them into cooldown rules.

For cost testing, the existing [BTIS capture schema](../../app/analytics/quant_archive.py) supplies fee-inclusive, size-exact runtime swap quotes. The first archived decision pin in each delay window must have a fresh, complete capture for the matched lifecycle. Reject late evidence, synthetic archives, mismatched blocks, missing sizes and cross-split exits. Do not skip a bad pin in search of a fill. For a BUY scenario the exit must sell **exactly the alpha returned by the entry quote**. Net TAO rao = exit output − entry input − 2 × archived non-swap cost per leg. Swap fees, slippage and pool impact already affect runtime output; do not deduct them twice. The no-trade comparator is zero on the same scored scenarios. SELL does not open a short. Separate event scenarios are not a funded portfolio equity curve; missing paired quotes yield null, not zero P&L.

## Result on the supplied export

Original SHA-256: `78c8d6fc97b03412448874f432d0da61850bde58fa6186e818dc56350e0da284`. The parser reconciles **100,375 messages = 99,765 alerts + 610 other messages**, with no duplicate message IDs. That is one more BUY than the earlier suffix-only scan: message **75423** puts “buy” *before* the subnet number. There are 46,727 BUY and 53,038 SELL alerts, 6,107 linked wallets and 95,992 distinct extrinsic references. These are not trade-ledger counts.

Under the default conservative filters, 83,522 alerts were eligible: 43,615 training, 9,417 validation and 30,490 test. The main exclusions were 7,591 unspecified/reserved subnet labels and 3,529 edited alerts. In the frozen test:

| Test of the hypothesis | Observed result |
| --- | --- |
| Does history predict the side of an arriving alert? | Global baseline **53.97%**, wallet/pair **54.10%**, campaign history **59.67%**, history + prior tick **58.01%**. Corresponding log losses: 0.6903, 0.6942, 0.6755, 0.6768; smaller is better. |
| Are large-wallet bursts same-side? | **31 of 34** short-gap pairs, from **8 wallets**. The busiest contributed 14 pairs. Others: 1,761 of 3,416 (51.6%). Only 9 of the 31 same-side large-wallet pairs repeated the exact displayed TAO ticket. |
| Is wallet-specific ticket size informative? | For 3,816 common cases, mean absolute log error **0.685** using wallet/side history vs **0.931** with the pooled-side median. This predicts a displayed order size, not the wallet's capital or optimal allocation. |
| Do quiet returns favor rising markets? | BUY followed an earlier uptick in 684/1,203 cases (56.9%), vs 601/1,530 (39.3%) after a downtick. Association, not a verified entry condition. |
| Do starts predict a profitable move? | Only **1,256 of 18,199** observed test starts had both delayed price marks. In **146** matched subnet/span/days, BUY-minus-SELL was **−114.2 log bp**, weekly 95% interval **[−311.0, +98.7]**. Across all eligible test alerts the analogous estimate was −25.8 log bp, interval [−125.2, +93.5]. |

**Interpretation:** the alerts support grouping short same-side bursts and modeling conditional behavior. They do not establish a profitable copy signal, an inventory cycle, or the algorithm generating the orders. No independent finalized receipts or paired execution quotes accompanied this export, so economically validated net results are **unavailable**. The result that would change that conclusion is an after-cost advantage for campaign starts on a later, uninspected period with independent chain and quote coverage.
