"""The photo / model / screenshot comparison (eval.compare)."""

from face2sliders.eval.compare import preset_amounts
from face2sliders.export.fpe_xml import RESET_AMOUNT, write_preset
from face2sliders.slider_basis.dbpf import ResourceKey

FACE_TYPE = 0x0358B08A


def test_reads_the_xml_face2sliders_writes(tmp_path):
    result = {
        "sliders": [
            {
                "name": "NoseWidth",
                "weight": 0.375,
                "face_key": {"type": "0x0358B08A", "group": "0x0", "instance": "0x07"},
            }
        ]
    }
    reset = [("NoseMass", ResourceKey(FACE_TYPE, 0, 8))]
    path = write_preset(result, "f2s_me", tmp_path / "out.xml", reset)
    assert preset_amounts([path]) == {7: 0.375, 8: RESET_AMOUNT}


def test_reads_blends_with_the_instance_straight_after_the_amount(tmp_path):
    """The element order of the presets from the first in-game test."""
    path = tmp_path / "editor.xml"
    path.write_text(
        "<FacePreset><Name>p</Name><Region>Nose</Region><FaceBlend><Name>NoseWide</Name>"
        "<Amount>0.25</Amount><Instance>7451785378909808421</Instance><Group>0</Group>"
        "<Type>56144010</Type></FaceBlend></FacePreset>"
    )
    assert preset_amounts([path]) == {7451785378909808421: 0.25}
