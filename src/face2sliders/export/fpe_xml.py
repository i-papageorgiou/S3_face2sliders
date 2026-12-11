"""Write Face Preset Editor XML with all sliders in one Head preset.

Section 5 of docs/sims3_slider_formats.md documents the XML format.
Use Tools → Batch Convert XMLs in Face Preset Editor to make a
.compblend preset, then package it with s3pe. The editor also allows
inspection and adjustment before packaging.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from face2sliders.slider_basis.dbpf import ResourceKey
from face2sliders.slider_basis.formats import FACE_TYPE

if TYPE_CHECKING:
    from face2sliders.slider_basis.landmark_basis import SliderBasis

# One Head preset is enough because the game applies sliders in all
# regions.
REGION = "Head"

# A Sim can carry face parts outside the slider basis. EyesRound is
# the Eye Shape half that leaves the young adult head unchanged. EA's
# presets set the other parts marked `hiddenInGame` in html/sims3.js.
EXTRA_PARTS = {
    "EyesRound": 0xD124EF9A1D0D9B4D,
    "EyesDown": 0x3733750858B3BEF3,
    "NoseBroadSharp": 0x1F2C7A9F36C30670,
    "NoseThinBlunt": 0xEACAA8BC083FB566,
    "MouthDown": 0xE0AF2A66ECFB96EA,
    "MouthLipsFull": 0xBFDC9D88F7C47063,
    "MouthLipsThin": 0x244DB6889FC2782D,
    "MouthUp": 0x8F5D90246CF87169,
}

Parts = Iterable[tuple[str, ResourceKey]]

# The game skips preset entries at exactly zero, preserving the Sim's
# value. It applies 0.000001 of a full slider, far below the visible
# MasterController step of 1/256. The in-game test on 2026-11-17
# confirmed the reset in data/tests/test3/reset_test, preset R6.
RESET_AMOUNT = 1e-6


def face_parts(basis: SliderBasis) -> list[tuple[str, ResourceKey]]:
    """List FACE names and keys for the basis and extra parts."""
    parts = list(zip(basis.names, basis.keys, strict=True))
    known = set(basis.keys)
    for name, instance in EXTRA_PARTS.items():
        key = ResourceKey(FACE_TYPE, 0, instance)
        if key not in known:
            parts.append((name, key))
    return parts


def reset_amount(amount: float) -> float:
    """Replace zero with the amount that resets the slider in-game."""
    return RESET_AMOUNT if amount == 0 else amount


def preset_blends(
    result: dict,
    reset: Parts = (),
) -> list[tuple[str, float, ResourceKey]]:
    """List (label, amount, FACE key) tuples in result order.

    Append each unset part in ``reset`` at the effective zero amount.
    The FACE key identifies the active slider half, whose amount is
    positive. The game applies just the listed parts. Include every
    part from ``face_parts`` to get the same face on every Sim.
    """
    blends = []
    for slider in result["sliders"]:
        key = slider["face_key"]
        face = ResourceKey(
            *(int(key[tag], 16) for tag in ("type", "group", "instance")),
        )
        blends.append((slider["name"], abs(float(slider["weight"])), face))
    listed = {key for _, _, key in blends}
    for name, key in reset:
        if key not in listed:
            blends.append((name, RESET_AMOUNT, key))
            listed.add(key)
    return blends


def preset_xml(result: dict, name: str, reset: Parts = ()) -> ET.ElementTree:
    """Build the preset XML for the result and the given editor name.

    Use ``reset`` to set otherwise unset face parts to effective zero.
    """
    root = ET.Element("FacePreset")
    # The first Name identifies the preset. Later Names label sliders.
    ET.SubElement(root, "Name").text = name
    ET.SubElement(root, "Region").text = REGION
    for label, amount, key in preset_blends(result, reset):
        blend = ET.SubElement(root, "FaceBlend")
        # The game identifies the slider by its key.
        ET.SubElement(blend, "Name").text = label
        ET.SubElement(blend, "Amount").text = repr(amount)
        # The reader wants decimal integers, not hex.
        for tag in ("type", "group", "instance"):
            value = str(getattr(key, tag))
            ET.SubElement(blend, tag.capitalize()).text = value
    ET.indent(root, space="  ")
    return ET.ElementTree(root)


def write_preset(result: dict, name: str, path: Path, reset: Parts) -> Path:
    """Write Face Preset Editor XML and return the output path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    preset_xml(result, name, reset).write(
        path,
        encoding="utf-8",
        xml_declaration=True,
    )
    return path
