# Paper fill timing and the mean-reversion exit

## Check an existing paper book without changing it

With the desktop paper service's guarded test-store settings, run:

```bash
python -m app.workers.paper --audit-clock --account <paper-account-name>
```

This is a read-only snapshot, not a worker pass. The JSON counts fills for the account and by the strategy that emitted the signal (not necessarily the strategy that opened the position). `price_before_signal` means the fill header predates the observation or completed evaluation; it is not an executable return. `legacy_without_receipt` does **not** mean the fill was timely. Missing or inconsistent timing evidence is reported separately. The report also works before the new migration.

**What prompted this change:** the December 12, 2026 read-only audit of paper account 34 found that all 799 fills used pre-evaluation block prices. Of 188 closed positions opened exclusively by one mean-reversion version, 47 had an explicit `z_invalidate` evaluation before closure and after entry (also inside the position's block interval). At the first post-evaluation block, none of the 47 had a recorded contemporaneous full-position sell quote. This checks one possible exit time using the historical recorded holdings; it does not assume an approval, simulate a fill, or establish what would have been earned.

## New real-time paper fills

The [pricing clock](../../app/paper/pricing.py) takes the latest of the observation, source header, completed evaluation, validation, applicable strategy approval and account opening. When these were all known at the source header, its contemporaneous quote can be used. Otherwise the clock locks the newest stored header at or after that decision and at or before paper looks at the order. A quote from before the decision is not used. The fill may use that evaluation header, or a header up to two blocks earlier that is still at or after the decision, when that is the newest stored quote. A later, more attractive quote cannot replace it. Admission may slip by those same two blocks while risk runs. After that the pass abstains and the next pass pins the new head.

The stored runtime quote must match the lifecycle, direction, exact permitted input and quote model; it must have positive net output and an observed fee. It must be captured after or at its header, not in the future, and not before the decision. A missing header keeps waiting. A missing quote keeps waiting so the collector can fetch the evaluation head. Sells use the same fresh quote. Risk and position sizing use the execution block. The ledger posts the runtime's net output in integer rao; the recorded fee is not subtracted a second time.

Before starting the updated paper worker or dashboard, apply [migration 0361](../../migrations/versions/0361_paper_execution_clock.py) to the guarded test store they use. The new version reads the receipt column when loading full fill records and writes it for timed paper fills. The migration adds a nullable receipt and validation-history index, with no backfill. Historical replay, prior ledger entries, and active strategy settings are not converted. The standalone clock audit also works on the old schema.

## A falsifiable mean-reversion change

The original exit waits for recovery on a new entry. A stored long at or below the invalidation z (default −3) stays blocked unless a new configuration sets `stop_enabled`, which sells it as `reversion_stop`. The [challenger](../../app/strategy/mean_reversion.py) keeps the same entries but emits `reversion_invalidated` at that threshold. The z-score uses the preceding closes, not the current close in its mean or standard deviation. Entry-only gates such as a range-bound regime cannot suppress an observed invalidation. Missing prices, zero variance or unknown holdings cannot manufacture a SELL. The ordinary hold, risk, expiry and quote checks still apply; a SELL signal does not guarantee a fill.

For a comparison, use a separate research configuration with `exit_policy: invalidation-exit-v1`; the baseline is `recovery-only-v0`. Do not mix either version's positions or exits in the other book. Freeze all other settings, start both flat with equal funding, include a no-trade cash baseline, and evaluate the same subsequent blocks without choosing the best period afterward. Compare net realized **and** liquidatable equity, drawdown, turnover and missed-quote rates—not just win rate. If liquidation marks are missing, report the comparison as unpriced rather than substituting a spot profit. An improvement in unit tests is not evidence of positive expectancy.
