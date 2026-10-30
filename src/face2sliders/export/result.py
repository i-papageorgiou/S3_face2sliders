"""The JSON result file: the handoff's "Output file" schema (format_version 1)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from face2sliders.conversion_fit.fit import FitResult
from face2sliders.conversion_fit.mapping import panel, to_mastercontroller
from face2sliders.slider_basis.landmark_basis import SliderBasis

FORMAT_VERSION = 1


def result_dict(
    result: FitResult, basis: SliderBasis, photo: str, multiplier: float, strategy: str
) -> dict:
    """Non-zero sliders, largest effect first. Halves that round to 0 in CAS are left out."""
    sliders = []
    for i in np.argsort(-result.impact):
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
                "face_key": {
                    "type": f"0x{key.type:08X}",
                    "group": f"0x{key.group:08X}",
                    "instance": f"0x{key.instance:016X}",
                },
            }
        )

    def mm(value: float | None) -> float | None:
        return None if value is None else round(value, 2)

    return {
        "format_version": FORMAT_VERSION,
        "photo": photo,
        "age_gender": basis.age_gender,
        "masterController_multiplier": multiplier,
        "sliders": sliders,
        # Draft addition: how well the fit matched the photo, as RMS landmark error.
        "fit": {
            "strategy": strategy,
            "rms_start_mm": mm(result.rms_start),
            "rms_fit_mm": mm(result.rms_fit),
            "rms_holdout_mm": mm(result.rms_holdout),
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
