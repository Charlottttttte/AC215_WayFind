"""Pairwise logistic regression (a linear RankNet), solved with Newton's method.

For one query, every pair (better course i, worse course j) contributes the loss
``log(1 + exp(-(s_i - s_j)))`` where ``s = w . x``. Minimising it pushes better courses
above worse ones. Newton's method converges in a few steps for this convex problem and
needs no learning rate or random initialisation, so training is fully deterministic.
"""

from __future__ import annotations

import numpy as np

from .labels import LabeledQuery


def preference_pairs(query: LabeledQuery, course_ids: list[str], unjudged_weight: float) -> list[tuple[int, int, float]]:
    """(better_row, worse_row, weight) pairs for one query's candidate rows.

    Judged pairs (including explicit grade 0 negatives) get weight 1. Judged-above-unjudged pairs are only
    a weak assumption -- an unjudged course might be relevant -- so they get
    ``unjudged_weight`` (< 1 means "trust this less").
    """
    grades = [query.relevance.get(course_id, 0) for course_id in course_ids]
    pairs = []
    for i, better in enumerate(grades):
        for j, worse in enumerate(grades):
            if better > worse:
                pairs.append((i, j, 1.0 if course_ids[j] in query.relevance else unjudged_weight))
    return pairs


def standardization(features: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mean = features.mean(axis=0)
    std = features.std(axis=0)
    return mean, np.where(std < 1e-9, 1.0, std)


def fit_pairwise(differences: np.ndarray, weights: np.ndarray, l2: float, max_iter: int = 100) -> tuple[np.ndarray, dict]:
    """Minimise the weighted mean pairwise logistic loss + l2 * ||w||^2."""
    n_pairs, dims = differences.shape
    if n_pairs == 0:
        raise ValueError("No preference pairs to train on")
    total = weights.sum()
    w = np.zeros(dims)
    for iteration in range(1, max_iter + 1):
        margin = differences @ w
        wrong = 0.5 * (1.0 - np.tanh(0.5 * margin))  # sigmoid(-margin), numerically stable
        gradient = -(differences.T @ (weights * wrong)) / total + 2 * l2 * w
        curvature = weights * wrong * (1.0 - wrong) / total
        hessian = (differences.T * curvature) @ differences + 2 * l2 * np.eye(dims)
        step = np.linalg.solve(hessian, gradient)
        w -= step
        if np.linalg.norm(step) < 1e-10:
            break
    margin = differences @ w
    loss = float((weights * np.logaddexp(0.0, -margin)).sum() / total + l2 * (w @ w))
    return w, {"iterations": iteration, "loss": loss, "pairs": int(n_pairs), "pair_accuracy": float(((margin > 0) * weights).sum() / total)}
