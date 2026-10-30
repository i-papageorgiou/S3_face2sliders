"""FACE weights ↔ MasterController values, and the CAS panel of each slider (Goal 2).

From the NRaas source (docs/sims3_slider_formats.md, section 7): display = round(256 × weight),
whatever the Slider Multiple setting, which only widens the range. A two-way slider shows its
negative side as a negative number. Not yet checked in game.
"""

from __future__ import annotations

from face2sliders.slider_basis.formats import REGION_FLAGS

STEPS = 256  # MasterController display units per weight unit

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
    """The signed number to type into CAS for one FACE half at ``weight``."""
    return direction * round(STEPS * weight)


def from_mastercontroller(value: int) -> tuple[float, int]:
    """(weight, direction) for a MasterController value: which half it sets, and how far."""
    return abs(value) / STEPS, -1 if value < 0 else 1


def panel(regions: int) -> str:
    for name, flag in REGION_FLAGS.items():
        if regions & flag and name in PANELS:
            return PANELS[name]
    return "Head & Ears"
