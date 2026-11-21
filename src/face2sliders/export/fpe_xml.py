"""Face Preset Editor XML: one Head preset holding every slider in a result.

Layout and reader rules are in docs/sims3_slider_formats.md, section 5. This is the alternative
to ``package.py``: the user turns the file into a .compblend preset with Face Preset Editor
(Tools → Batch Convert XMLs) and packs it with s3pe, or checks and tweaks it there first.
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

# The game applies every slider in a preset whatever its region, so one Head preset is enough.
REGION = "Head"

# Face parts the slider basis leaves out that a Sim's face can still carry: EyesRound, one half of
# Eye Shape, which moves nothing on the young adult head, and the parts only EA's presets set
# (`hiddenInGame` in html/sims3.js, which lists the same instances).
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

# Amount that resets a face part. The game skips preset entries at exactly 0, so a part listed
# at 0 keeps whatever value the Sim had (seen in game, 2026-11-17: presets only added to the
# face). A tiny non-zero amount is applied, and it moves nothing visibly: 0.000001 of a full
# slider, far under one MasterController step (1/256). Confirmed in game to reset the face
# (data/tests/test3/reset_test, preset R6, 2026-11-17).
RESET_AMOUNT = 1e-6


def face_parts(basis: SliderBasis) -> list[tuple[str, ResourceKey]]:
    """(name, FACE key) of every face part a preset resets: the basis's, then ``EXTRA_PARTS``."""
    parts = list(zip(basis.names, basis.keys, strict=True))
    known = set(basis.keys)
    for name, instance in EXTRA_PARTS.items():
        key = ResourceKey(FACE_TYPE, 0, instance)
        if key not in known:
            parts.append((name, key))
    return parts


def reset_amount(amount: float) -> float:
    """``amount``, with 0 replaced by ``RESET_AMOUNT`` so the game applies it."""
    return RESET_AMOUNT if amount == 0 else amount


def preset_blends(result: dict, reset: Parts = ()) -> list[tuple[str, float, ResourceKey]]:
    """(label, amount, FACE key) per slider of a ``result_dict``, in result order, then each
    ``reset`` part the result doesn't set, at ``RESET_AMOUNT`` (in effect 0).

    The amount is positive on the active half's FACE resource; the key says which half. The game
    sets each part a preset lists and leaves the rest of the face as it was, so only a preset that
    lists every part (``face_parts``) gives the same face whatever Sim it is applied to.
    """
    blends = []
    for slider in result["sliders"]:
        key = slider["face_key"]
        face = ResourceKey(*(int(key[tag], 16) for tag in ("type", "group", "instance")))
        blends.append((slider["name"], abs(float(slider["weight"])), face))
    listed = {key for _, _, key in blends}
    for name, key in reset:
        if key not in listed:
            blends.append((name, RESET_AMOUNT, key))
            listed.add(key)
    return blends


def preset_xml(result: dict, name: str, reset: Parts = ()) -> ET.ElementTree:
    """The preset for a ``result_dict``. ``name`` is the preset's name in the editor; ``reset``
    lists the face parts to set to 0 where the result doesn't set them."""
    root = ET.Element("FacePreset")
    # The reader takes the first Name as the preset name; any later Name is a slider label.
    ET.SubElement(root, "Name").text = name
    ET.SubElement(root, "Region").text = REGION
    for label, amount, key in preset_blends(result, reset):
        blend = ET.SubElement(root, "FaceBlend")
        ET.SubElement(blend, "Name").text = label  # label only; the game uses the key
        ET.SubElement(blend, "Amount").text = repr(amount)
        # The reader wants decimal integers, not hex.
        for tag in ("type", "group", "instance"):
            ET.SubElement(blend, tag.capitalize()).text = str(getattr(key, tag))
    ET.indent(root, space="  ")
    return ET.ElementTree(root)


def write_preset(result: dict, name: str, path: Path, reset: Parts) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    preset_xml(result, name, reset).write(path, encoding="utf-8", xml_declaration=True)
    return path
