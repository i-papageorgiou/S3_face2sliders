"""Write version 1 of the handoff's JSON result format."""

from __future__ import annotations

import json
from pathlib import Path

from face2sliders.conversion_fit.align import CAMERA_TERMS
from face2sliders.conversion_fit.fit import FitResult
from face2sliders.conversion_fit.mapping import (
    FIXED_SLIDERS,
    panel,
    to_mastercontroller,
)
from face2sliders.slider_basis.landmark_basis import SliderBasis

FORMAT_VERSION = 1


def result_dict(
    result: FitResult,
    basis: SliderBasis,
    photo: str,
    multiplier: float,
    strategy: str,
    settings: dict | None = None,
) -> dict:
    """Report nonzero fitted sliders by effect, then fixed sliders.

    Skip slider halves that round to zero in CAS.
    """
    sliders = []
    fixed = [s in FIXED_SLIDERS for s in basis.sliders]
    ordered = sorted(
        range(len(basis.sliders)),
        key=lambda i: (fixed[i], -result.impact[i]),
    )
    for i in ordered:
        value = to_mastercontroller(result.weights[i], basis.directions[i])
        if value == 0:
            continue
        key = basis.keys[i]
        sliders.append(
            {
                "rank": len(sliders) + 1,
                "name": basis.sliders[i],  # FBLN name used for display
                "source": "EA",
                "panel": panel(basis.regions[i]),
                "masterController": value,
                "weight": round(float(result.weights[i]), 4),
                "fixed": fixed[i],  # a set default, not fitted to the photo
                "face_key": {
                    "type": f"0x{key.type:08X}",
                    "group": f"0x{key.group:08X}",
                    "instance": f"0x{key.instance:016X}",
                },
            }
        )

    def mm(value: float | None) -> float | None:
        return None if value is None else round(value, 2)

    camera = {}
    if result.nuisance is not None:  # fitted with the camera terms
        camera["camera"] = {
            term: round(float(value), 2)
            for term, value in zip(CAMERA_TERMS, result.nuisance, strict=True)
        }

    return {
        "format_version": FORMAT_VERSION,
        "photo": photo,
        "age_gender": basis.age_gender,
        "masterController_multiplier": multiplier,
        "sliders": sliders,
        # Draft addition for fit quality measured by RMS error.
        "fit": {
            "strategy": strategy,
            # The game basis uses 2D effects from calibration.
            "basis": "game" if basis.flat else "mesh",
            **(settings or {}),
            # Halves excluded because of measurement noise.
            "below_noise": [
                f"{basis.sliders[i]} {'+' if basis.directions[i] > 0 else '-'}"
                for i in result.below_noise
            ],
            "rms_start_mm": mm(result.rms_start),
            "rms_fit_mm": mm(result.rms_fit),
            "rms_holdout_mm": mm(result.rms_holdout),
            # Include head turn, camera distance and 2D alignment
            # when the fit used conversion_fit.align.CAMERA_TERMS.
            **camera,
        },
    }


def write_result(result: dict, path: Path | None = None) -> None:
    """Print the JSON or write it to ``path``."""
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if path is None:
        print(text)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n")
