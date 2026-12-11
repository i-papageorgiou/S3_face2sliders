"""Map FACE weights to MasterController values and CAS panels (Goal 2).

From the NRaas source (docs/sims3_slider_formats.md, section 7): display
= round(256 × weight), whatever the Slider Multiple setting, which only
widens the range. A two-way slider (two FACE halves) shows its negative
side as a negative number; a slider with one FACE half is one-way (docs
section 6). Not yet checked in game.
"""

from __future__ import annotations

import numpy as np

from face2sliders.slider_basis.formats import REGION_FLAGS
from face2sliders.slider_basis.landmark_basis import SliderBasis

STEPS = 256  # MasterController display units per weight unit

# Sliders that aren't face shape, so the fit leaves them alone, set to a
# fixed MasterController value in every result instead. Eyelash
# Thickness moves the eye-outline landmarks, so the fit used to push it
# to the maximum; −102 puts the handle 30% along the bar from the thin
# end. The value has to be written: applying a preset resets the eye
# sliders it touches to 0.
FIXED_SLIDERS = {"EyeLashThickness": -102}

# FACE region flag → CAS panel. Anything not listed is on Head & Ears.
# Brow sliders are placed on Eyes as a best guess; check in CAS.
PANELS = {
    "Eyes": "Eyes",
    "TranslateEyes": "Eyes",
    "Brow": "Eyes",
    "Nose": "Nose",
    "Mouth": "Mouth",
    "TranslateMouth": "Mouth",
}


def to_mastercontroller(weight: float, direction: int) -> int:
    """Return the signed CAS value for a FACE half at this weight."""
    return direction * round(STEPS * weight)


def from_mastercontroller(value: int) -> tuple[float, int]:
    """Return the FACE weight and direction for a CAS value."""
    return abs(value) / STEPS, -1 if value < 0 else 1


def fixed_weights(basis: SliderBasis) -> np.ndarray:
    """Return the (S,) FACE weights for FIXED_SLIDERS on this basis.

    Skip fixed sliders that are absent from the basis.
    """
    weights = np.zeros(len(basis.sliders))
    for slider, value in FIXED_SLIDERS.items():
        weight, direction = from_mastercontroller(value)
        for i, (name, d) in enumerate(
            zip(basis.sliders, basis.directions, strict=True),
        ):
            if name == slider and d == direction:
                weights[i] = weight
    return weights


def panel(regions: int) -> str:
    """Return the CAS panel for a set of FACE region flags."""
    for name, flag in REGION_FLAGS.items():
        if regions & flag and name in PANELS:
            return PANELS[name]
    return "Head & Ears"
