"""One face digest → the JSON result. Shared by ``face2sliders fit`` and the CAS Studio server,
so the page shows the same values the command writes.
"""

from __future__ import annotations

from pathlib import Path

from face2sliders.config import Config
from face2sliders.conversion_fit import HOLDOUT, L1, L2, STRATEGY
from face2sliders.conversion_fit.align import align_offset, align_raw, photo_points
from face2sliders.conversion_fit.fit import FitResult, fit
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
) -> tuple[dict, FitResult]:
    """The ``result_dict`` for a usable digest (``face["ok"]`` true), and the raw fit."""
    points = photo_points(face)
    if strategy == "offset":
        canonical, _ = canonical_face(config.landmarker_model)
        target = align_offset(points, basis, canonical)
    else:
        target = align_raw(points, basis)
    result = fit(
        basis,
        target,
        multiplier=config.mastercontroller_multiplier,
        max_sliders=config.max_sliders,
        l1=l1,
        l2=l2,
        holdout=holdout,
    )
    out = result_dict(result, basis, photo, config.mastercontroller_multiplier, strategy)
    return out, result
