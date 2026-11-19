# Known limitations

- The working tree is missing the chain reader and collectors that `HEAD` still records under `BTIS/app/`. One hundred twenty files are deleted and not committed. Phase 01 did not restore them.
- Production is on Alembic `0001`. BTAS tables exist only on `btis_test` at `0003`.
- Spot, fee, gamma, and quote weight are NULL on all 25,671 pool rows. Moving-price bits are populated and are not a price.
- No classified trade, candle, flow, whale, indicator, feature, or TAO/USD row is stored.
- Subnet snapshots stop at block 9,541,948. Pools continue to 9,542,121.
- The span is about 41 minutes. Lookbacks of 20 and 30 bars, and a 4-hour rotation, do not fit.
- No lifecycle has ended, so netuid reuse is not observed.
- EMA, RSI, MACD, Bollinger, and ATR are unimplemented. Regime rules, score normalization, quote sizes, correlation minimum, and the alert cooldown are unset.
- Whale percentile and price-impact rules are not implemented.
- The one-hour soak was stopped early. It is not rerun.
- No strategy can be evaluated on this sample without inventing prices.
