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
    STRENGTH,
)
from face2sliders.conversion_fit.align import align_offset, align_raw, align_raw_2d, photo_points
from face2sliders.conversion_fit.fit import FitResult, fit
from face2sliders.conversion_fit.mapping import FIXED_SLIDERS, fixed_weights
from face2sliders.export.result import result_dict
from face2sliders.slider_basis import SliderBasis, canonical_face


def basis_path(config: Config, age_gender: str) -> Path:
    """The mesh basis: slider effects from the game's 3D head model (``convert``)."""
    return config.data_dir / "basis" / f"{age_gender}.npz"


def game_basis_path(config: Config, age_gender: str) -> Path:
    """The game basis: slider effects measured in CAS screenshots (``calibrate build``)."""
    return config.data_dir / "basis" / f"{age_gender}.game.npz"


def fit_basis_path(config: Config, age_gender: str) -> Path:
    """The basis a fit uses unless told otherwise: the game basis when it exists, else the mesh
    basis. In game (test 4) the game basis cut the error to the photo by 72% and the mesh basis
    made it worse (notes/goal6_fit.md)."""
    game = game_basis_path(config, age_gender)
    return game if game.is_file() else basis_path(config, age_gender)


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
    strength: float | None = None,
    cap: float | None = None,
) -> tuple[dict, FitResult]:
    """The ``result_dict`` for a usable digest (``face["ok"]`` true), and the raw fit.

    ``depth_weight`` and ``min_effect`` default by basis: ``DEPTH_WEIGHT`` and 0 for a mesh
    basis, 0 and ``NOISE_MM`` for a game basis (``basis.flat``), which is fitted in 2D.
    ``strength`` defaults by age and gender (``STRENGTH``, else 1); ``cap`` (the largest weight
    in the result, after ``strength``; 0.5 = ±128) is off by default.
    """
    points = photo_points(face)
    if depth_weight is None:
        depth_weight = 0.0 if basis.flat else DEPTH_WEIGHT
    if min_effect is None:
        min_effect = NOISE_MM if basis.flat else 0.0
    if strength is None:
        strength = STRENGTH.get(basis.age_gender, 1.0)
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
        strength=strength,
        cap=cap,
    )
    result.weights = result.weights + fixed
    settings = {
        "depth_weight": depth_weight,
        "balance": balance,
        "min_effect_mm": min_effect,
        "strength": strength,
        "cap": cap,
    }
    out = result_dict(result, basis, photo, config.mastercontroller_multiplier, strategy, settings)
    return out, result
