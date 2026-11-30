"""One face digest → the JSON result. Shared by ``face2sliders fit`` and the CAS Studio server,
so the page shows the same values the command writes.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from face2sliders.config import Config
from face2sliders.conversion_fit import (
    BALANCE,
    CAMERA,
    CAMERA_PENALTY,
    DEPTH_WEIGHT,
    HOLDOUT,
    L1,
    L2,
    NOISE_MM,
    STRATEGY,
    STRENGTH,
    TILT_DEG,
)
from face2sliders.conversion_fit.align import (
    CAMERA_TERMS,
    align_offset,
    align_raw,
    align_raw_2d,
    camera_directions,
    photo_points,
    tilt_points,
)
from face2sliders.conversion_fit.fit import FitResult, fit
from face2sliders.conversion_fit.mapping import FIXED_SLIDERS, fixed_weights
from face2sliders.export.result import result_dict
from face2sliders.slider_basis import SliderBasis, canonical_face


def basis_path(config: Config, age_gender: str) -> Path:
    """The mesh basis: slider effects from the game's 3D head model (``convert``)."""
    return config.data_dir / "basis" / f"{age_gender}.npz"


def game_basis_path(config: Config, age_gender: str) -> Path:
    """The game basis: slider effects measured in CAS screenshots (``calibrate build``), cleaned
    when ``raw_game_basis_path`` stands beside it."""
    return config.data_dir / "basis" / f"{age_gender}.game.npz"


def raw_game_basis_path(config: Config, age_gender: str) -> Path:
    """The game basis as measured: one detection per screenshot, no averaging or smoothing."""
    return config.data_dir / "basis" / f"{age_gender}.game.raw.npz"


def cleaned_basis_path(config: Config, age_gender: str) -> Path | None:
    """The cleaned game basis, or None when ``calibrate build`` hasn't made one: a ``.game.npz``
    without the raw file beside it comes from an earlier version, which didn't clean."""
    game = game_basis_path(config, age_gender)
    built = game.is_file() and raw_game_basis_path(config, age_gender).is_file()
    return game if built else None


def fit_basis_path(config: Config, age_gender: str) -> Path:
    """The basis a fit uses unless told otherwise: the game basis as measured when it exists,
    else the mesh basis. In game (test 4) the game basis cut the error to the photo by 72% and
    the mesh basis made it worse (notes/goal6_fit.md). The cleaned game basis stays opt-in: no
    cleaned version won blind round 2."""
    for path in (raw_game_basis_path(config, age_gender), game_basis_path(config, age_gender)):
        if path.is_file():
            return path
    return basis_path(config, age_gender)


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
    camera: bool = CAMERA,
    camera_penalty: dict[str, float] | None = None,
    tilt_deg: float = TILT_DEG,
) -> tuple[dict, FitResult]:
    """The ``result_dict`` for a usable digest (``face["ok"]`` true), and the raw fit.

    ``depth_weight`` and ``min_effect`` default by basis: ``DEPTH_WEIGHT`` and 0 for a mesh
    basis, 0 and ``NOISE_MM`` for a game basis (``basis.flat``), which is fitted in 2D.
    ``strength`` defaults by age and gender (``STRENGTH``, else 1); ``cap`` (the largest weight
    in the result, after ``strength``; 0.5 = ±128) is off by default. ``camera`` also solves for
    the photo's head turn, camera distance and 2D line-up (``align.camera_directions``), reported
    under ``fit.camera``; it needs a game basis. ``camera_penalty`` replaces entries of
    ``CAMERA_PENALTY``: a very large one holds that term at 0. ``tilt_deg`` first tips the
    photo's head nose-down by that many degrees (``align.tilt_points``); it needs a game basis
    and is for photos, not game screenshots.
    """
    if camera and not basis.flat:
        raise ValueError("The camera terms need a game basis (`calibrate build`).")
    if camera_penalty and not camera:
        raise ValueError("camera_penalty needs camera=True.")
    if unknown := set(camera_penalty or {}) - set(CAMERA_TERMS):
        raise ValueError(f"Unknown camera terms: {sorted(unknown)}")
    if tilt_deg and not basis.flat:
        raise ValueError("The photo tilt needs a game basis (`calibrate build`).")
    points = photo_points(face)
    if tilt_deg:
        canonical, _ = canonical_face(config.landmarker_model)
        points = tilt_points(points, canonical, tilt_deg)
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
    nuisance = penalty = None
    if camera:
        canonical, _ = canonical_face(config.landmarker_model)
        nuisance = camera_directions(target, basis, canonical)
        held = CAMERA_PENALTY | (camera_penalty or {})
        penalty = np.array([held[term] for term in CAMERA_TERMS])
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
        nuisance=nuisance,
        nuisance_penalty=penalty,
    )
    result.weights = result.weights + fixed
    settings = {
        "depth_weight": depth_weight,
        "balance": balance,
        "min_effect_mm": min_effect,
        "strength": strength,
        "cap": cap,
        "tilt_deg": tilt_deg,
    }
    out = result_dict(result, basis, photo, config.mastercontroller_multiplier, strategy, settings)
    return out, result
