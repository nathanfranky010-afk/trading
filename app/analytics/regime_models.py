"""Train on separate contiguous lifecycle sequences. Outside training use forward filtering only."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

REGIME_VERSION = "btas-gaussian-regimes-v1"
DIMENSIONS = ("log_return_1", "realized_volatility", "liquidity_change")
STATES = 3
VARIANCE_FLOOR = 0.01  # in training-standardized units
EM_STEPS = 20


def _normalize(rows):
    return rows / rows.sum(axis=-1, keepdims=True)


def _emissions(x, means, variances):
    log_density = -0.5 * (np.log(variances) + (x[:, None, :] - means)**2 / variances).sum(axis=2)
    # Removing a per-observation constant preserves every state probability.
    return np.exp(np.maximum(log_density - log_density.max(axis=1, keepdims=True), -700))


def _kmeans(x):
    centers = [x[np.argmin(x[:, 0])]]
    for _ in range(STATES - 1):
        distances = ((x[:, None, :] - centers)**2).sum(axis=2).min(axis=1)
        centers.append(x[np.argmax(distances)])
    centers = np.array(centers)
    for _ in range(40):
        membership = ((x[:, None, :] - centers)**2).sum(axis=2).argmin(axis=1)
        if len(np.unique(membership)) != STATES:
            return None
        updated = np.stack([x[membership == s].mean(axis=0) for s in range(STATES)])
        if np.allclose(centers, updated):
            break
        centers = updated
    return centers[np.argsort(centers[:, 0], kind="stable")]


def _expectations(emission, transition, initial):
    """Scaled forward/backward posterior and expected adjacent-state counts within ONE training sequence."""
    forward = np.empty_like(emission)
    forward[0] = _normalize(initial * emission[0])
    for t in range(1, len(emission)):
        forward[t] = _normalize((forward[t - 1] @ transition) * emission[t])
    backward = np.ones(STATES)
    occupancy = np.empty_like(forward)
    occupancy[-1] = forward[-1]
    counts = np.zeros_like(transition)
    for t in range(len(emission) - 2, -1, -1):
        next_weight = emission[t + 1] * backward
        joint = forward[t, :, None] * transition * next_weight
        counts += joint / joint.sum()
        backward = _normalize(transition @ next_weight)
        occupancy[t] = _normalize(forward[t] * backward)
    return occupancy, counts


@dataclass(frozen=True)
class RegimeModels:
    center: np.ndarray
    scale: np.ndarray
    centroids: np.ndarray
    cluster_transitions: np.ndarray
    means: np.ndarray
    variances: np.ndarray
    transition: np.ndarray
    initial: np.ndarray

    def filter(self, observation, previous):
        x = (observation - self.center) / self.scale
        cluster = int(((self.centroids - x)**2).sum(axis=1).argmin())
        prior = self.initial if previous is None else previous @ self.transition
        posterior = _normalize(prior * _emissions(x[None, :], self.means, self.variances)[0])
        next_state = posterior @ self.transition
        cluster_prediction = self.cluster_transitions[cluster] @ self.centroids[:, 0]
        hmm_prediction = next_state @ self.means[:, 0]
        return posterior, {
            "cluster": cluster, "filtered_probabilities": posterior.tolist(),
            "next_state_probabilities": next_state.tolist(),
            "cluster_next_log_return": float(self.center[0] + self.scale[0] * cluster_prediction),
            "hmm_next_log_return": float(self.center[0] + self.scale[0] * hmm_prediction),
        }

    def parameters(self):
        return {name: value.tolist() for name, value in vars(self).items()}


def fit_regimes(sequences: list[np.ndarray]) -> RegimeModels | None:
    """Deterministic k-means baseline and diagonal Gaussian HMM (Baum–Welch, training data only)."""
    if sum(map(len, sequences)) < 4 * STATES or sum(len(s) - 1 for s in sequences) < 2 * STATES:
        return None
    raw = np.concatenate(sequences)
    center, scale = raw.mean(axis=0), raw.std(axis=0)
    scale[scale < 1e-12] = 1.0
    x = (raw - center) / scale
    centroids = _kmeans(x)
    if centroids is None:
        return None
    membership = ((x[:, None, :] - centroids)**2).sum(axis=2).argmin(axis=1)
    if len(np.unique(membership)) < STATES:
        return None
    bounds = np.cumsum([len(s) for s in sequences])[:-1]
    transitions = np.ones((STATES, STATES))
    for labels in np.split(membership, bounds):
        np.add.at(transitions, (labels[:-1], labels[1:]), 1)
    cluster_transition = _normalize(transitions)
    transition = cluster_transition.copy()
    initial = np.full(STATES, 1 / STATES)
    means = centroids.copy()
    variances = np.maximum([x[membership == s].var(axis=0) for s in range(STATES)], VARIANCE_FLOOR)
    for _ in range(EM_STEPS):
        counts = np.ones_like(transition)
        starts = np.ones(STATES)
        weights = []
        for emission in np.split(_emissions(x, means, variances), bounds):
            gamma, pairs = _expectations(emission, transition, initial)
            counts += pairs
            starts += gamma[0]
            weights.append(gamma)
        weights = np.concatenate(weights)
        mass = weights.sum(axis=0)
        if mass.min() < 1e-8:
            return None
        means = weights.T @ x / mass[:, None]
        variance = (weights[:, :, None] * (x[:, None, :] - means)**2).sum(axis=0) / mass[:, None]
        variances = np.maximum(variance, VARIANCE_FLOOR)
        transition, initial = _normalize(counts), _normalize(starts)
    order = np.argsort(means[:, 0], kind="stable")
    return RegimeModels(center, scale, centroids, cluster_transition, means[order], variances[order],
                        transition[np.ix_(order, order)], initial[order])
