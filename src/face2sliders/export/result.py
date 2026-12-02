"""The JSON result file: the handoff's "Output file" schema (format_version 1)."""

from __future__ import annotations

import json
from pathlib import Path

from face2sliders.conversion_fit.align import CAMERA_TERMS
from face2sliders.conversion_fit.fit import FitResult
from face2sliders.conversion_fit.mapping import FIXED_SLIDERS, panel, to_mastercontroller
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
    """Non-zero sliders, largest effect first, then the fixed ones (``FIXED_SLIDERS``, not
    fitted). Halves that round to 0 in CAS are left out."""
    sliders = []
    fixed = [s in FIXED_SLIDERS for s in basis.sliders]
    for i in sorted(range(len(basis.sliders)), key=lambda i: (fixed[i], -result.impact[i])):
        value = to_mastercontroller(result.weights[i], basis.directions[i])
        if value == 0:
            continue
        key = basis.keys[i]
        sliders.append(
            {
                "rank": len(sliders) + 1,
                "name": basis.sliders[i],  # FBLN name; CAS display names are not known yet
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
        # Draft addition: how well the fit matched the photo, as RMS landmark error.
        "fit": {
            "strategy": strategy,
            # "game": slider effects measured in game (`face2sliders calibrate`), 2D
            "basis": "game" if basis.flat else "mesh",
            **(settings or {}),
            # Halves left out: their effect is within the measurement noise (`min_effect_mm`).
            "below_noise": [
                f"{basis.sliders[i]} {'+' if basis.directions[i] > 0 else '-'}"
                for i in result.below_noise
            ],
            "rms_start_mm": mm(result.rms_start),
            "rms_fit_mm": mm(result.rms_fit),
            "rms_holdout_mm": mm(result.rms_holdout),
            # Head turn, camera distance and 2D line-up relative to the Sim head's camera
            # (``conversion_fit.align.CAMERA_TERMS``); only with the camera terms.
            **camera,
        },
    }


def write_result(result: dict, path: Path | None = None) -> None:
    """Prints the JSON, or writes it to ``path``."""
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if path is None:
        print(text)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n")
