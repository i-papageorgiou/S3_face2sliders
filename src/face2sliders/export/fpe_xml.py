"""Face Preset Editor XML: one Head preset holding every slider in a result.

Layout and reader rules are in docs/sims3_slider_formats.md, section 5. The user turns the file
into a .compblend preset with Face Preset Editor (File → Batch Convert XMLs); nothing here
writes game files.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

# The game applies every slider in a preset whatever its region, so one Head preset is enough.
REGION = "Head"


def preset_xml(result: dict, name: str) -> ET.ElementTree:
    """The preset for a ``result_dict``. ``name`` is the preset's name in the editor."""
    root = ET.Element("FacePreset")
    # The reader takes the first Name as the preset name; any later Name is a slider label.
    ET.SubElement(root, "Name").text = name
    ET.SubElement(root, "Region").text = REGION
    for slider in result["sliders"]:
        key = slider["face_key"]
        blend = ET.SubElement(root, "FaceBlend")
        ET.SubElement(blend, "Name").text = slider["name"]  # label only; the game uses the key
        # Positive amount on the active half's FACE resource; the key says which half.
        ET.SubElement(blend, "Amount").text = repr(abs(float(slider["weight"])))
        # The reader wants decimal integers, not hex.
        for tag in ("type", "group", "instance"):
            ET.SubElement(blend, tag.capitalize()).text = str(int(key[tag], 16))
    ET.indent(root, space="  ")
    return ET.ElementTree(root)


def write_preset(result: dict, name: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    preset_xml(result, name).write(path, encoding="utf-8", xml_declaration=True)
    return path
