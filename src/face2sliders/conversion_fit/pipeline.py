"""One face digest → the JSON result. Shared by ``face2sliders fit`` and the CAS Studio server,
so the page shows the same values the command writes.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from face2sliders.config import Config
from face2sliders.conversion_fit import (
    BALANCE,
    DEPTH_WEIGHT,
    HOLDOUT,
    L1,
    L2,
    NOISE_MM,
    STRATEGY,
)
from face2sliders.conversion_fit.align import align_offset, align_raw, align_raw_2d, photo_points
from face2sliders.conversion_fit.fit import FitResult, fit
from face2sliders.conversion_fit.mapping import FIXED_SLIDERS, fixed_weights
from face2sliders.export.result import result_dict
from face2sliders.slider_basis import SliderBasis, canonical_face


def basis_path(config: Config, age_gender: str) -> Path:
    return config.data_dir / "basis" / f"{age_gender}.npz"


def fit_face(
    face: dict,
    photo: str,
    basis: SliderBasis,
    config: Config,
    strategy: str = STRATEGY,
    l1: float = L1,
    l2: float = L2,
    holdout: float = HOLDOUT,
    depth_weight: float | None = None,
    balance: bool = BALANCE,
    min_effect: float | None = None,
) -> tuple[dict, FitResult]:
    """The ``result_dict`` for a usable digest (``face["ok"]`` true), and the raw fit.

    ``depth_weight`` and ``min_effect`` default by basis: ``DEPTH_WEIGHT`` and 0 for a mesh
    basis, 0 and ``NOISE_MM`` for a game basis (``basis.flat``), which is fitted in 2D.
    """
    points = photo_points(face)
    if depth_weight is None:
        depth_weight = 0.0 if basis.flat else DEPTH_WEIGHT
    if min_effect is None:
        min_effect = NOISE_MM if basis.flat else 0.0
    if basis.flat:
        if strategy == "offset":
            raise ValueError("The offset strategy needs a mesh basis; a game basis has no depth.")
        target = align_raw_2d(points, basis)
    elif strategy == "offset":
        canonical, _ = canonical_face(config.landmarker_model)
        target = align_offset(points, basis, canonical)
    else:
        target = align_raw(points, basis)
    # Fixed sliders (eyelashes) are part of the head the shape sliders are fitted to.
    fixed = fixed_weights(basis)
    result = fit(
        basis,
        target - np.tensordot(fixed, basis.deltas, 1),
        multiplier=config.mastercontroller_multiplier,
        l1=l1,
        l2=l2,
        holdout=holdout,
        exclude=set(FIXED_SLIDERS),
        depth_weight=depth_weight,
        balance=balance,
        min_effect=min_effect,
    )
    result.weights = result.weights + fixed
    settings = {"depth_weight": depth_weight, "balance": balance, "min_effect_mm": min_effect}
    out = result_dict(result, basis, photo, config.mastercontroller_multiplier, strategy, settings)
    return out, result
