"""Solving for slider weights (Goal 6).

The Sims head at the landmarks is modelled as ``base + Σ weight_i × deltas_i``, one weight per
FACE half. The fit is bounded least squares with an elastic net penalty:

    minimise ‖A w − b‖² + l1 Σ w + l2 ‖w‖²,   0 ≤ w ≤ multiplier

Because every weight is non-negative, the l1 term folds into the ridge rows
(``√l2 · w_i + l1 / (2√l2)``)², so ``scipy.optimize.lsq_linear`` solves it exactly.
Distances are in millimetres inside the solver, so l1 and l2 are in mm² per weight unit.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import lsq_linear

from face2sliders.slider_basis.landmark_basis import SliderBasis

MM = 1000.0  # basis units (metres) → millimetres


@dataclass
class FitResult:
    weights: np.ndarray  # (S,) per FACE half, 0 … multiplier; at most one half per slider
    impact: np.ndarray  # (S,) RMS landmark movement from that half at its weight, mm
    rms_start: float  # mm, photo target vs the base head, before any slider
    rms_fit: float  # mm, after the fit, on the landmarks the fit saw
    rms_holdout: float | None  # mm, after the fit, on landmarks hidden from it


def _system(basis: SliderBasis, target: np.ndarray, landmarks: np.ndarray):
    """A (3L, S) and b (3L,) for the given landmark rows, in mm."""
    a = basis.deltas[:, landmarks].reshape(len(basis.deltas), -1).T * MM
    b = (target - basis.base)[landmarks].ravel() * MM
    return a, b


def _rms(residual: np.ndarray, n_landmarks: int) -> float:
    return float(np.sqrt((residual**2).sum() / max(n_landmarks, 1)))


def _impact(a: np.ndarray, weights: np.ndarray, n_landmarks: int) -> np.ndarray:
    return np.sqrt(((a * weights) ** 2).sum(0) / max(n_landmarks, 1))


def _pairs(basis: SliderBasis) -> list[list[int]]:
    """Row indices of each slider's FACE halves (one or two)."""
    rows: dict[str, list[int]] = {}
    for i, slider in enumerate(basis.sliders):
        rows.setdefault(slider, []).append(i)
    return list(rows.values())


def _solve(a, b, cols, multiplier: float, l1: float, l2: float) -> np.ndarray:
    weights = np.zeros(a.shape[1])
    if len(cols) == 0:
        return weights
    a, n = a[:, cols], len(cols)
    if l2 > 0:
        a = np.vstack([a, np.sqrt(l2) * np.eye(n)])
        b = np.r_[b, np.full(n, -l1 / (2 * np.sqrt(l2)))]
    weights[cols] = lsq_linear(a, b, bounds=(0, multiplier)).x
    return weights


def _one_side(weights: np.ndarray, pairs: list[list[int]], directions: list[int]) -> np.ndarray:
    """Keeps one half active per two-way slider: the net amount goes to the larger side."""
    out = weights.copy()
    for rows in pairs:
        if len(rows) != 2:
            continue
        pos, neg = sorted(rows, key=lambda r: -directions[r])
        net = weights[pos] - weights[neg]
        out[pos], out[neg] = max(net, 0.0), max(-net, 0.0)
    return out


def fit(
    basis: SliderBasis,
    target: np.ndarray,
    multiplier: float = 1.0,
    max_sliders: int = 25,
    l1: float = 1.0,
    l2: float = 1.0,
    holdout: float = 0.0,
    seed: int = 0,
) -> FitResult:
    """Slider weights that move the base head towards ``target`` (478, 3) at the landmarks.

    ``holdout`` hides that share of the landmarks from the fit and reports the error on them,
    to show whether extra sliders fit the face or just noise.
    """
    if l1 > 0 and l2 <= 0:
        raise ValueError("The l1 penalty needs l2 > 0 (it is folded into the l2 rows).")
    landmarks = np.flatnonzero(basis.valid)
    hidden = np.zeros(len(landmarks), bool)
    if holdout > 0:
        rng = np.random.default_rng(seed)
        hidden[rng.choice(len(landmarks), round(holdout * len(landmarks)), replace=False)] = True
    seen = landmarks[~hidden]
    a, b = _system(basis, target, seen)
    pairs = _pairs(basis)

    # Fit every slider, keep the strongest few, then refit with only those.
    weights = _solve(a, b, np.arange(a.shape[1]), multiplier, l1, l2)
    impact = _impact(a, _one_side(weights, pairs, basis.directions), len(seen))
    ranked = sorted(pairs, key=lambda rows: -impact[rows].sum())
    keep = [rows for rows in ranked if impact[rows].sum() > 0][:max_sliders]
    cols = np.array(sorted(r for rows in keep for r in rows), int)
    weights = _one_side(_solve(a, b, cols, multiplier, l1, l2), pairs, basis.directions)

    a_all, b_all = _system(basis, target, landmarks)
    rms_holdout = None
    if hidden.any():
        a_h, b_h = _system(basis, target, landmarks[hidden])
        rms_holdout = _rms(a_h @ weights - b_h, hidden.sum())
    return FitResult(
        weights=weights,
        impact=_impact(a_all, weights, len(landmarks)),
        rms_start=_rms(b_all, len(landmarks)),
        rms_fit=_rms(a @ weights - b, len(seen)),
        rms_holdout=rms_holdout,
    )
