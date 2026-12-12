"""Frozen chronological analytics experiment. Decisions and subsequently scored outcomes are separate."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
from decimal import Decimal

import numpy as np

from app.analytics.liquidity import MODEL_VERSION
from app.analytics.quant_archive import Archive
from app.analytics.quant_features import FEATURE_VERSION, FactorRow, factor_rows, source_ref
from app.analytics.regime_models import DIMENSIONS, EM_STEPS, REGIME_VERSION, VARIANCE_FLOOR, fit_regimes
from app.analytics.whale_tracking.migration import MIGRATION_VERSION, migration_evidence, switch_basis, switch_outcome
from app.application.score_publication import payload_checksum
from app.strategy.quant_fusion import CANDIDATE_THRESHOLD, FUSION_VERSION, RIDGE, calibrate, fit_fusion

STUDY_VERSION = "btis-quant-study-v1"


def _vector(row, names):
    values = [row.value(name) for name in names]
    return None if None in values else [float(value) for value in values]


def _sequences(rows, spec):
    histories = defaultdict(list)
    for (block, life), row in rows.items():
        vector = _vector(row, DIMENSIONS)
        if block < spec.calibration_from and vector is not None:
            histories[life].append((block, vector))
    sequences = []
    for history in histories.values():
        current = []
        last = None
        for block, vector in history:
            if last is not None and block - last != spec.stride_blocks:
                sequences.append(np.asarray(current))
                current = []
            current.append(vector)
            last = block
        sequences.append(np.asarray(current))
    return sequences


def _round_trip(row, later, spec):
    if later is None:
        return None
    return quoted_round_trip(row.capture, later.capture, spec)


def quoted_round_trip(first, last, spec):
    """One research notional, two size-exact runtime quotes on the same lifecycle."""
    if first.market.lifecycle_id != last.market.lifecycle_id or last.market.block_number <= first.market.block_number:
        return None
    size = spec.reference_rao
    entry = first.quote("tao_to_alpha", size)
    if entry is None or not entry.output_rao:
        return None
    exit_quote = last.quote("alpha_to_tao", entry.output_rao)
    if exit_quote is None:
        return None
    committed = size + spec.extra_cost_per_leg_rao
    return {"entry_block": first.market.block_number, "exit_block": last.market.block_number,
            "input_tao_rao": size, "alpha_rao": entry.output_rao, "output_tao_rao": exit_quote.output_rao,
            "extra_cost_per_leg_rao": spec.extra_cost_per_leg_rao, "committed_tao_rao": committed,
            "net_tao_rao": exit_quote.output_rao - spec.extra_cost_per_leg_rao - committed, "entry_fee_tao_rao": entry.fee_rao,
            "exit_fee_alpha_rao": exit_quote.fee_rao, "entry_source": source_ref(first),
            "exit_source": source_ref(last), "quote_model": MODEL_VERSION}


def _labeled(rows, spec, start, stop):
    vectors, targets, keys = [], [], []
    for (block, life), row in rows.items():
        label_end = block + spec.stride_blocks
        if block < start or label_end >= stop:
            continue  # strict purge at BOTH training and calibration boundaries
        x = _vector(row, spec.factors)
        label = _round_trip(row, rows.get((label_end, life)), spec)
        if x is not None and label is not None:
            vectors.append(x)
            targets.append(float(Decimal(label["net_tao_rao"]) / label["committed_tao_rao"]))
            keys.append((block, life, label_end))
    return vectors, targets, keys


def rolling_regime(row: FactorRow):
    trend, vol, liquidity = (row.value(k) for k in ("trend_t", "volatility_ratio", "liquidity_change"))
    state = None
    if trend is not None:
        state = "uncertain"
        if abs(trend) <= 1:
            state = "range"
        elif abs(trend) >= 2:
            state = "uptrend" if trend > 0 else "downtrend"
    elif row.value("realized_volatility") == 0 and row.value("mean_log_return") == 0:
        state = "range"
    volatility = None
    if vol is not None:
        volatility = "normal"
        if vol >= 2:
            volatility = "high"
        elif vol <= Decimal("0.5"):
            volatility = "low"
    mean = row.value("mean_log_return")
    return_regime = None
    if mean is not None:
        return_regime = "flat" if mean == 0 else "positive" if mean > 0 else "negative"
    return {"trend": state, "volatility": volatility, "return_regime": return_regime,
            "liquidity_contraction": None if liquidity is None else liquidity < 0,
            "rolling_next_log_return": None if mean is None else float(mean)}


def _fusion_signal(row, spec, model, calibrators):
    missing = [name for name in spec.factors if row.value(name) is None]
    if missing or model is None:
        return {"action": "ABSTAIN", "reason": "missing_factors" if missing else "insufficient_training", "missing": missing}
    scores = model.score(_vector(row, spec.factors))
    for name, key in (("ridge", "ridge_net_return"), ("aggregate", "aggregate_score")):
        fit = calibrators.get(name)
        scores[name + "_probability"] = None if fit is None else fit.probability(scores[key])
    probability = scores["ridge_probability"]
    quote = row.capture.quote("tao_to_alpha", spec.reference_rao)
    reason = None
    if probability is None:
        reason = "insufficient_calibration"
    elif quote is None or not quote.output_rao or row.value("entry_impact") is None:
        reason = "missing_executable_entry"
    elif scores["ridge_net_return"] <= 0 or probability < CANDIDATE_THRESHOLD:
        reason = "insufficient_net_edge"
    return {**scores, "action": "ABSTAIN" if reason else "RESEARCH_CANDIDATE", "reason": reason}


def _feature_report(row: FactorRow):
    report = {}
    for name, f in row.factors.items():
        value = None
        if f.value is not None:
            value = int(f.value) if name.endswith("_rao") else str(f.value)
        report[name] = {
            "value": value, "version": f.feature_version, "block": f.as_of_block, "source": f.source_id,
            "observed_at": f.observed_at.isoformat() if f.observed_at else None,
            "available_at": f.available_at.isoformat() if f.available_at else None,
            "inputs": f.inputs, "parameters": f.parameters, "quality": f.quality, "missing_reason": f.missing_reason,
        }
    return report


def _mean(series):
    return None if not series else float(np.mean(series))


def _fit(rows, spec):
    sequences = _sequences(rows, spec)
    regimes = fit_regimes(sequences)
    x, y, train = _labeled(rows, spec, 0, spec.calibration_from)
    model = fit_fusion(spec.factors, x, y) if len({b for b, _, _ in train}) >= 3 else None
    cx, cy, calibration = _labeled(rows, spec, spec.calibration_from, spec.test_from)
    calibrators = {}
    if model is not None and len({b for b, _, _ in calibration}) >= 2:
        outputs = [model.score(v) for v in cx]
        for name, key in (("ridge", "ridge_net_return"), ("aggregate", "aggregate_score")):
            calibrators[name] = calibrate([s[key] for s in outputs], [t > 0 for t in cy])
    metadata = {
        "training_keys": train, "calibration_keys": calibration, "ridge_penalty": RIDGE,
        "candidate_threshold": CANDIDATE_THRESHOLD, "regime_dimensions": DIMENSIONS,
        "regime_training_sequences": [len(s) for s in sequences], "em_steps": EM_STEPS,
        "variance_floor": VARIANCE_FLOOR, "regime_parameters": None if regimes is None else regimes.parameters(),
        "fusion_parameters": None if model is None else model.parameters(),
        "sigmoids": {k: None if v is None else asdict(v) for k, v in calibrators.items()},
        "training_base_rate": _mean([t > 0 for t in y]),
    }
    return regimes, model, calibrators, metadata


def _rotation(archive, observed):
    spec = archive.spec
    complete_scans = {}
    for frame in archive.frames:
        captures = observed.get(frame.block, {})
        if frame.trade_universe is not None and set(frame.trade_universe) == captures.keys():
            complete_scans[frame.block] = captures
    flows, scores = [], []
    for frame in archive.frames:
        if frame.block < spec.test_from:
            continue
        window = [complete_scans.get(frame.block - lag * spec.stride_blocks, {})
                  for lag in range(spec.window - 1, -1, -1)]
        evidence = migration_evidence(archive, frame, window)
        current = window[-1]
        later = observed.get(frame.block + spec.stride_blocks, {})
        for edge in evidence["edges"]:
            if not edge["persistent"]:
                continue
            a, b = edge["source"], edge["destination"]
            if a not in current or b not in current:
                edge["switch"] = {"status": "missing_current_lifecycle"}
                continue
            edge["switch"] = switch_basis(current[a], current[b], spec.reference_rao, spec.extra_cost_per_leg_rao)
            scores.append({"block": frame.block, "exit_block": frame.block + spec.stride_blocks,
                           "source": a, "destination": b,
                           "outcome": switch_outcome(edge["switch"], later.get(a), later.get(b))})
        flows.append({"block": frame.block, **evidence})
    return flows, scores


def run_study(archive: Archive) -> dict:
    spec = archive.spec
    rows = factor_rows(archive)
    regimes, model, calibrators, fit = _fit(rows, spec)
    decisions, outcomes = [], []
    previous_state, observed, sources, peer_universes = {}, defaultdict(dict), {}, {}
    squared_errors = {"rolling": [], "cluster": [], "hmm": []}
    brier = {"training_base_rate": [], "aggregate": [], "ridge": []}
    candidate_net = []
    for (block, life), row in rows.items():
        observed[block][life] = row.capture
        if row.peers is not None and row.peers.source_id not in peer_universes:
            peer_universes[row.peers.source_id] = {"block": block, "block_hash": row.frame.block_hash,
                "members": row.peers.members, "inputs": row.peers.inputs, "observed_at": row.peers.observed_at.isoformat(),
                "available_at": row.peers.available_at.isoformat()}
        m = row.capture.market
        sources[source_ref(row.capture)] = {"lifecycle_id": life, "netuid": row.capture.netuid,
            "block": block, "hash": m.block_hash, "source_id": m.source_id, "available_block": row.capture.available_block,
            "observed_at": m.observed_at.isoformat(), "available_at": m.available_at.isoformat()}
        if block < spec.calibration_from:
            continue
        reading = rolling_regime(row)
        vector = _vector(row, DIMENSIONS)
        if regimes is not None and vector is not None:
            last, state = previous_state.get(life, (None, None))
            posterior, prediction = regimes.filter(np.asarray(vector), state if last == block - spec.stride_blocks else None)
            previous_state[life] = block, posterior
            reading.update(prediction)
        if block < spec.test_from:
            continue
        signal = _fusion_signal(row, spec, model, calibrators)
        identity = {"block": block, "block_hash": row.frame.block_hash, "lifecycle_id": life}
        decisions.append({**identity, "decision_at": row.frame.decision_at.isoformat(), "features": _feature_report(row),
                          "regime": reading, "fusion": signal})
        later = rows.get((block + spec.stride_blocks, life))
        actual = None if later is None else later.value("log_return_1")
        if actual is not None and "hmm_next_log_return" in reading and reading["rolling_next_log_return"] is not None:
            for arm, errors in squared_errors.items():
                errors.append((reading[arm + "_next_log_return"] - float(actual))**2)
        label = _round_trip(row, later, spec)
        outcomes.append({**identity, "round_trip": label})
        if label is None:
            continue
        positive = int(label["net_tao_rao"] > 0)
        if signal.get("aggregate_probability") is not None and signal.get("ridge_probability") is not None:
            for arm, p in (("training_base_rate", fit["training_base_rate"]), ("aggregate", signal["aggregate_probability"]),
                           ("ridge", signal["ridge_probability"])):
                brier[arm].append((p - positive)**2)
        if signal["action"] == "RESEARCH_CANDIDATE":
            candidate_net.append(label["net_tao_rao"])
    flows, switch_scores = _rotation(archive, observed)
    return {
        "version": STUDY_VERSION, "execution_enabled": False, "network": archive.network,
        "dataset_revision": archive.dataset_revision, "data_kind": archive.data_kind,
        "input_sha256": payload_checksum(archive.model_dump_json()), "spec": spec.model_dump(mode="json"),
        "versions": {"features": FEATURE_VERSION, "regime": REGIME_VERSION, "fusion": FUSION_VERSION,
                     "migration": MIGRATION_VERSION, "quotes": MODEL_VERSION},
        "fit": fit, "sources": sources, "peer_universes": peer_universes, "decisions": decisions, "outcomes": outcomes, "migration": flows,
        "switch_outcomes": switch_scores,
        "holdout": {"frames": len(flows), "frames_without_visible_markets": sum(
                        not observed.get(f.block) for f in archive.frames if f.block >= spec.test_from),
                    "decisions": len(decisions), "abstained": sum(d["fusion"]["action"] == "ABSTAIN" for d in decisions),
                    "net_labels": sum(o["round_trip"] is not None for o in outcomes),
                    "regime_common_n": len(squared_errors["hmm"]), "next_log_return_mse": {k: _mean(v) for k,v in squared_errors.items()},
                    "fusion_common_n": len(brier["ridge"]), "net_positive_brier": {k: _mean(v) for k,v in brier.items()},
                    "labeled_candidates": len(candidate_net), "candidate_net_sum_rao": sum(candidate_net) if candidate_net else None},
    }
