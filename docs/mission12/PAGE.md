# Mission 12 simulations page

`/btbs` reads stored research rows and does not write them. While the dataset, hypothesis, and comparison tables are empty, the page says `No stored experiment.` A run with no fold says `No stored fold.` A run with no trial says `No stored trial.`

A stored dataset shows its status and block bounds. A hypothesis shows its state, including `regimes_absent`. A comparison shows the rule names and leaves a missing return difference withheld. A fold shows its train and test bounds, the purged block, and the frozen EMA lengths. A trial shows the training score. The holdout score stays withheld when it was not stored. POST on the page is refused.
