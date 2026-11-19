# ML model cards

No model is trained. `app/strategy/ml.py` returns `BLOCKED` with reason `data_gate`. Enabling the strategy raises `ConfigError`. A feature version other than the configured schema is `feature_version` and is not scored. `fit_baseline` refuses every call. The chronological split keeps a row only when its block is before `train_end - embargo`, and it rejects a test window that starts before `train_end`.

## Gate that is not met

- Spot or execution prices are absent.
- The observed span is 208 blocks, about 41 minutes.
- Feature rows and TAO/USD history are empty.
- Outcome labels would need a future horizon that this sample does not contain.

## Rules if the gate is later approved

Start with logistic regression or a regularized linear model. Fit only on the training window. Use a chronological split, a purge and embargo where labels overlap, and a final window that is not used for fitting. Record the artifact hash, feature schema, sample coverage, dates, hyperparameters, seed, and metrics. Reject a feature version the model was not trained on. If the artifact or the features are missing, the strategy returns `BLOCKED` and does not invent a score.

No card claims a probability until calibration is reported. No card promotes a model to production.
