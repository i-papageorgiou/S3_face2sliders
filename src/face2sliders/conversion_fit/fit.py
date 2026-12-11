"""Solving for slider weights (Goal 6).

The Sims head at the landmarks is modelled as
``base + Σ weight_i × deltas_i``, with one weight per FACE half. The
fit uses bounded least squares with an elastic net penalty.

    minimise ‖A w − b‖² + l1 Σ w + l2 ‖w‖²,   0 ≤ w ≤ multiplier

Distances are in millimetres inside the solver, so l1 and l2 are in mm²
per weight unit.

Three options shape what "close" means:

- ``depth_weight`` scales each landmark's depth (z) difference. Depth
  from one photo is a guess and the test screenshots only show x and y,
  so depth counts for less (0 for a game basis, which has none).
- ``balance`` weights the landmarks so the face outline, eyes, eyebrows,
  nose and lips each carry the same total, and the landmarks in none of
  them together ``REST_WEIGHT`` of that. Without it the cheeks and
  forehead, which hold most landmarks, outvote the eyes and brows. The
  weights average 1, so l1 and l2 keep their scale.
- ``min_effect`` leaves out every half that moves the landmarks less
  than that (RMS, mm, at full strength). For a game basis that is the
  measurement noise of one screenshot: a half whose measured effect is
  within it would fit noise. They are listed in ``below_noise``.
- ``strength`` multiplies the fitted weights before anything is
  reported, so the errors and impacts describe the face actually made
  (``conversion_fit.STRENGTH`` per age and gender).
- ``cap`` is the largest weight reported, after ``strength`` (0.5 = ±128
  in MasterController). It lowers the solver's upper bound to
  ``cap / strength``. The solver applies it during the fit. Other
  sliders can compensate for the ones at the cap. A fit that already
  respects the cap keeps the same weights.

``nuisance`` holds target movements that are not face shape, such as the
camera terms of ``align.camera_directions``: movement c_k of nuisance k
explains part of the target without any slider. They are solved for
beside the weights, with their own penalty p_k:

    minimise ‖A w + N c − b‖² + l1 Σ w + l2 ‖w‖² + Σ p_k c_k²

c has a closed form for any w, so it is folded out of A and b before the
slider solve, and reported in ``FitResult.nuisance``.

Reported errors (``rms_*``, ``impact``) are plain 3D distances,
unweighted, so runs with different options compare. With ``nuisance``,
``rms_fit`` and ``rms_holdout`` are what is left after both the sliders
and the fitted nuisance movement.

Every allowed slider takes part, so the fit gets as close to the photo
as the sliders can. The l1 penalty keeps a slider at 0 when it would
barely help.

The weights are found the way they will be written: fit both halves of
each two-way slider, keep the side with the larger net amount, then
refit with only those halves.

Each set is solved from the normal equations: with ``H = AᵀA + l2 I``
and ``q = Aᵀb − l1/2``, the objective is ``wᵀHw − 2qᵀw + ‖b‖²``.
Factoring the set's block of ``H`` as ``RᵀR`` turns it into
``‖R w − R⁻ᵀ q‖² + const``, a non-negative least-squares problem the
size of the set.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.linalg import cholesky, solve_triangular
from scipy.optimize import nnls

from face2sliders.slider_basis.landmark_basis import SliderBasis
from face2sliders.slider_basis.regions import REGIONS

MM = 1000.0  # basis units (metres) → millimetres
JITTER = 1e-9  # keeps the Cholesky factor defined when l2 is 0
# With balance, weight outside the regions relative to one region.
REST_WEIGHT = 0.5


@dataclass
class FitResult:
    """Store fitted slider weights, landmark errors, and diagnostics."""

    # (S,) per FACE half, 0 to multiplier. At most one half per slider.
    weights: np.ndarray
    # (S,) RMS landmark movement from that half at its weight, in mm.
    impact: np.ndarray
    rms_start: float  # mm, photo target vs the base head, before any slider
    rms_fit: float  # mm, after the fit, on the landmarks the fit saw
    rms_holdout: float | None  # mm, after the fit, on landmarks hidden from it
    # Halves left out by min_effect.
    below_noise: list[int] = field(default_factory=list)
    nuisance: np.ndarray | None = None  # (K,) fitted nuisance amounts


def region_weights(valid: np.ndarray, rest: float = REST_WEIGHT) -> np.ndarray:
    """Weight landmarks so each region has the same total influence.

    The valid entries have mean 1, and invalid entries are 0. The
    landmarks outside ``REGIONS`` get ``rest`` times one region's total.
    """
    weights = np.zeros(len(valid))
    taken = ~valid
    for ids in REGIONS.values():
        rows = np.zeros(len(valid), bool)
        rows[ids] = True
        # A landmark on two region outlines counts for the first.
        rows &= ~taken
        if rows.any():
            weights[rows] = 1 / rows.sum()
        taken |= rows
    if (~taken).any():
        weights[~taken] = rest / (~taken).sum()
    return weights / weights[valid].mean()


def half_effects(basis: SliderBasis) -> np.ndarray:
    """Return per-half RMS movement over valid landmarks.

    The (S,) output gives movement in mm at weight 1.
    """
    d = basis.deltas[:, basis.valid] * MM
    return np.sqrt((d**2).sum(2).mean(1))


def _columns(
    moves: np.ndarray,
    landmarks: np.ndarray,
    depth: float = 1.0,
    weights: np.ndarray | None = None,
) -> np.ndarray:
    """Build a (3L, M) matrix of landmark movements in mm.

    Select L landmark rows from the (M, 478, 3) input. Scale z by
    ``depth`` and each landmark's rows by the square root of its weight.
    This multiplies each squared error by the landmark's weight.
    """
    d = moves[:, landmarks] * (np.array([1.0, 1.0, depth]) * MM)
    if weights is not None:
        d = d * np.sqrt(weights[landmarks])[:, None]
    return d.reshape(len(moves), -1).T


def _system(
    basis: SliderBasis,
    target: np.ndarray,
    landmarks: np.ndarray,
    depth: float = 1.0,
    weights: np.ndarray | None = None,
):
    """Return the slider and target movements in the fit system.

    Use ``_columns`` for the (3L, S) slider matrix and (3L,) target.
    """
    b = _columns((target - basis.base)[None], landmarks, depth, weights)[:, 0]
    return _columns(basis.deltas, landmarks, depth, weights), b


def _fold_out(
    a: np.ndarray,
    b: np.ndarray,
    n: np.ndarray,
    penalty: np.ndarray,
):
    """Remove the nuisance movements from the fit system.

    Return A and b with the best nuisance amounts c folded in, plus a
    function giving c for a set of weights.
    The penalty goes in as extra rows √p_k c_k = 0. Removing from both
    sides everything the nuisance columns (3L + K, K) can explain leaves
    a plain problem in the weights alone.
    """
    k = n.shape[1]
    q, r = np.linalg.qr(np.vstack([n, np.diag(np.sqrt(penalty))]))
    a_all = np.vstack([a, np.zeros((k, a.shape[1]))])
    b_all = np.r_[b, np.zeros(k)]

    def amounts(weights: np.ndarray) -> np.ndarray:
        return solve_triangular(r, q.T @ (b_all - a_all @ weights))

    return a_all - q @ (q.T @ a_all), b_all - q @ (q.T @ b_all), amounts


def _rms(residual: np.ndarray, n_landmarks: int) -> float:
    return float(np.sqrt((residual**2).sum() / max(n_landmarks, 1)))


def _impact(
    a: np.ndarray,
    weights: np.ndarray,
    n_landmarks: int,
) -> np.ndarray:
    return np.sqrt(((a * weights) ** 2).sum(0) / max(n_landmarks, 1))


def _pairs(basis: SliderBasis) -> list[list[int]]:
    """Row indices of each slider's FACE halves (one or two)."""
    rows: dict[str, list[int]] = {}
    for i, slider in enumerate(basis.sliders):
        rows.setdefault(slider, []).append(i)
    return list(rows.values())


def _bounded(h: np.ndarray, q: np.ndarray, upper: float) -> np.ndarray:
    """argmin xᵀhx − 2qᵀx with 0 ≤ x ≤ upper (h positive definite).

    ``nnls`` handles the lower bound. Weights that pass ``upper`` are
    pinned there and the rest solved again; a pinned weight whose
    gradient points back inside is released.
    """
    n = len(q)
    pinned = np.zeros(n, bool)
    x = np.zeros(n)
    for _ in range(2 * n + 1):
        free = ~pinned
        x = np.where(pinned, upper, 0.0)
        if free.any():
            hf = h[np.ix_(free, free)]
            qf = q[free] - h[np.ix_(free, pinned)] @ x[pinned]
            r = cholesky(hf + JITTER * np.eye(len(qf)))  # upper: RᵀR = hf
            x[free] = nnls(r, solve_triangular(r, qf, trans="T"))[0]
        over = free & (x > upper)
        if over.any():
            pinned |= over
            continue
        # The objective would drop by lowering a released weight.
        release = pinned & (h @ x - q > 0)
        if not release.any():
            break
        pinned &= ~release
    return np.minimum(x, upper)


class _Problem:
    """Model one photo's penalised fit for any set of FACE halves."""

    def __init__(
        self,
        a: np.ndarray,
        b: np.ndarray,
        multiplier: float,
        l1: float,
        l2: float,
    ):
        self.size = a.shape[1]
        self.h = a.T @ a + l2 * np.eye(self.size)
        self.q = a.T @ b - l1 / 2
        self.bb = float(b @ b)
        self.multiplier = multiplier

    def solve(self, cols: list[int]) -> tuple[np.ndarray, float]:
        """Return the best weights and objective using only ``cols``."""
        weights = np.zeros(self.size)
        if not cols:
            return weights, self.bb
        h = self.h[np.ix_(cols, cols)]
        q = self.q[cols]
        x = _bounded(h, q, self.multiplier)
        weights[cols] = x
        return weights, float(x @ h @ x - 2 * q @ x + self.bb)


def _fit_set(
    problem: _Problem,
    chosen: list[int],
    pairs,
    directions,
) -> tuple[np.ndarray, float]:
    """Fit the chosen sliders with at most one FACE half per slider.

    Return the weights and objective for the selected ``pairs`` indices.
    """
    cols = sorted(i for s in chosen for i in pairs[s])
    weights, _ = problem.solve(cols)
    active = []
    for s in chosen:
        rows = pairs[s]
        if len(rows) == 1:
            active += [r for r in rows if weights[r] > 0]
            continue
        pos, neg = sorted(rows, key=lambda r: -directions[r])
        net = weights[pos] - weights[neg]
        active += [pos] if net > 0 else [neg] if net < 0 else []
    return problem.solve(sorted(active))


def fit(
    basis: SliderBasis,
    target: np.ndarray,
    multiplier: float = 1.0,
    l1: float = 1.0,
    l2: float = 1.0,
    holdout: float = 0.0,
    seed: int = 0,
    exclude: frozenset[str] | set[str] = frozenset(),
    depth_weight: float = 1.0,
    balance: bool = False,
    min_effect: float = 0.0,
    strength: float = 1.0,
    cap: float | None = None,
    nuisance: np.ndarray | None = None,
    nuisance_penalty: np.ndarray | None = None,
) -> FitResult:
    """Fit the base head to the (478, 3) target landmarks.

    ``holdout`` hides that share of the landmarks from the fit and
    reports the error on them, to show whether extra sliders fit the
    face or just noise. Sliders named in ``exclude`` are never used;
    their weights stay 0. ``depth_weight``, ``balance``, ``min_effect``,
    ``strength``, ``cap`` and ``nuisance`` (K, 478, 3; metres of target
    movement per unit) are described at the top of this module.
    ``nuisance_penalty`` (K,) is in mm² per unit², and must be above 0.
    """
    if l1 > 0 and l2 <= 0:
        raise ValueError(
            "The l1 penalty needs l2 > 0 (it keeps the problem well-posed).",
        )
    landmarks = np.flatnonzero(basis.valid)
    hidden = np.zeros(len(landmarks), bool)
    if holdout > 0:
        rng = np.random.default_rng(seed)
        hidden[
            rng.choice(
                len(landmarks),
                round(holdout * len(landmarks)),
                replace=False,
            )
        ] = True
    seen = landmarks[~hidden]
    rows = region_weights(basis.valid) if balance else None
    bound = multiplier
    if cap is not None and strength > 0:
        # Keep weight × strength within the cap.
        bound = min(multiplier, cap / strength)
    a_fit, b_fit = _system(basis, target, seen, depth_weight, rows)
    if nuisance is not None:
        if nuisance_penalty is None or np.any(
            np.asarray(nuisance_penalty) <= 0,
        ):
            raise ValueError(
                "Every nuisance movement needs a penalty above 0.",
            )
        a_fit, b_fit, amounts = _fold_out(
            a_fit,
            b_fit,
            _columns(nuisance, seen, depth_weight, rows),
            np.asarray(nuisance_penalty),
        )
    problem = _Problem(a_fit, b_fit, bound, l1, l2)

    weak = half_effects(basis) < min_effect
    pairs = []
    for halves in _pairs(basis):
        kept = [i for i in halves if not weak[i]]
        if kept and basis.sliders[halves[0]] not in exclude:
            pairs.append(kept)
    weights, _ = _fit_set(
        problem,
        list(range(len(pairs))),
        pairs,
        basis.directions,
    )
    # The nuisance amounts describe the photo, so they come from the
    # weights as fitted.
    found = None if nuisance is None else amounts(weights)
    weights = weights * strength

    def error(ids: np.ndarray) -> float:
        a, b = _system(basis, target, ids)
        if found is not None:
            b = b - _columns(nuisance, ids) @ found
        return _rms(a @ weights - b, len(ids))

    a_all, b_all = _system(basis, target, landmarks)
    weak_rows = np.flatnonzero(weak)
    return FitResult(
        weights=weights,
        impact=_impact(a_all, weights, len(landmarks)),
        rms_start=_rms(b_all, len(landmarks)),
        rms_fit=error(seen),
        rms_holdout=error(landmarks[hidden]) if hidden.any() else None,
        below_noise=[i for i in weak_rows if basis.sliders[i] not in exclude],
        nuisance=found,
    )
