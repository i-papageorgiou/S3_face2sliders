"""Preset export: CBLN bytes, the .package writer, and the shared slider extraction."""

from __future__ import annotations

import io
import struct
from types import SimpleNamespace

import pytest
from PIL import Image

from face2sliders.export.fpe_xml import (
    EXTRA_PARTS,
    RESET_AMOUNT,
    face_parts,
    preset_blends,
    preset_xml,
    reset_amount,
)
from face2sliders.export.package import (
    CBLN_TYPE,
    FACE_TYPE,
    HEAD,
    MOUTH,
    THUMB_GROUPS,
    THUMB_TYPES,
    cbln_bytes,
    package_bytes,
    preset_key,
    preset_package_bytes,
    thumbnail_pngs,
    write_preset_package,
)
from face2sliders.slider_basis.dbpf import ResourceKey, read_package_index, read_resource

# "face2sliders Mouth" as Face Preset Editor converted it (Tools → Batch Convert XMLs) in the
# first in-game test; that preset loaded in CAS.
FPE_MOUTH = bytes.fromhex(
    "02000000120000006600610063006500320073006c006900640065007200730020004d006f007500740068"
    "00040000001020010003000000bb274f3e9cdacc9101e27b8c000000008ab058035f298b3ebef9662ae55d"
    "b794000000008ab05803bf0ebc3efa38e64d17dc0783000000008ab05803"
)
MOUTH_BLENDS = [
    (0.2023, ResourceKey(FACE_TYPE, 0, 10122933083814288028)),  # MouthDepthIn
    (0.2718, ResourceKey(FACE_TYPE, 0, 10716137077191670206)),  # MouthOut
    (0.3673, ResourceKey(FACE_TYPE, 0, 9441757136454826234)),  # TranslateMouthDown
]


def _result(*sliders: tuple[str, float, int]) -> dict:
    return {
        "sliders": [
            {
                "name": name,
                "weight": weight,
                "face_key": {
                    "type": f"{FACE_TYPE:#010x}",
                    "group": "0x00000000",
                    "instance": f"{instance:#018x}",
                },
            }
            for name, weight, instance in sliders
        ]
    }


def test_cbln_matches_face_preset_editor():
    assert cbln_bytes("face2sliders Mouth", MOUTH, MOUTH_BLENDS) == FPE_MOUTH


def test_preset_id_is_fnv64_of_name():
    # The IDs Face Preset Editor put in its s3pe file names.
    assert preset_key("face2sliders Nose") == ResourceKey(CBLN_TYPE, 0, 0x53C1E0C6F652A91B)
    assert preset_key("face2sliders Mouth").instance == 0xD3E2EA2C9BBC0ED7


def test_package_round_trip(tmp_path):
    resources = {
        ResourceKey(CBLN_TYPE, 0, 1): b"first",
        ResourceKey(CBLN_TYPE, 0, 0xFFFFFFFF00000002): FPE_MOUTH,
    }
    path = tmp_path / "test.package"
    path.write_bytes(package_bytes(resources))
    index = read_package_index(path)
    assert set(index) == set(resources)
    for key, data in resources.items():
        assert not index[key].compressed
        assert read_resource(path, index[key]) == data


def test_preset_package(tmp_path):
    result = _result(("NoseScaleDown", -0.375, 0x1234), ("JawWide", 0.25, 0x5678))
    reset = [("NoseScaleUp", ResourceKey(FACE_TYPE, 0, 0x9ABC))]
    path = write_preset_package(
        result, "f2s_person", tmp_path / "out" / "f2s_person.package", reset
    )
    index = read_package_index(path)
    assert list(index) == [preset_key("f2s_person")]

    data = read_resource(path, index[preset_key("f2s_person")])
    name_len = struct.unpack_from("<i", data, 4)[0]
    pos = 8 + 2 * name_len
    preset_type, flags, count = struct.unpack_from("<iiI", data, pos)
    assert data[8:pos].decode("utf-16-le") == "f2s_person"
    assert (preset_type, flags, count) == (HEAD, 0x12010, 3)
    blends = [struct.unpack_from("<fQII", data, pos + 12 + 20 * i) for i in range(count)]
    assert blends[0] == (0.375, 0x1234, 0, FACE_TYPE)
    # The reset part, at the reset amount (stored as a 32-bit float).
    assert blends[2] == (pytest.approx(RESET_AMOUNT, rel=1e-6), 0x9ABC, 0, FACE_TYPE)


def _image_bytes(size: int, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (size, size), "#1a6cc0").save(buf, format=fmt)
    return buf.getvalue()


def test_thumbnail_pngs_make_every_size():
    pngs = thumbnail_pngs(_image_bytes(256))
    assert list(pngs) == [32, 128, 256]
    for size, png in pngs.items():
        with Image.open(io.BytesIO(png)) as im:
            assert (im.format, im.mode, im.size) == ("PNG", "RGBA", (size, size))


@pytest.mark.parametrize("data", [_image_bytes(100), _image_bytes(256, "JPEG"), b"not an image"])
def test_thumbnail_pngs_reject_other_images(data):
    with pytest.raises(ValueError):
        thumbnail_pngs(data)


def test_preset_package_with_thumbnails(tmp_path):
    # The layout of data/tests/test2, whose labels showed in game: every size for every human
    # age and gender, keyed by the preset's ID.
    pngs = thumbnail_pngs(_image_bytes(256))
    path = tmp_path / "p.package"
    path.write_bytes(preset_package_bytes("f2s_person", HEAD, MOUTH_BLENDS, pngs))
    index = read_package_index(path)
    preset = preset_key("f2s_person")
    assert len(index) == 1 + 3 * 12
    assert len(THUMB_GROUPS) == 12 and {0x11002, 0x11040, 0x12002, 0x12040} <= set(THUMB_GROUPS)
    for group in THUMB_GROUPS:
        for size, png in pngs.items():
            key = ResourceKey(THUMB_TYPES[size], group, preset.instance)
            assert read_resource(path, index[key]) == png


def test_xml_and_package_share_sliders():
    result = _result(("NoseScaleDown", -0.375, 0x1234))
    assert preset_blends(result) == [("NoseScaleDown", 0.375, ResourceKey(FACE_TYPE, 0, 0x1234))]
    blend = preset_xml(result, "p").getroot().find("FaceBlend")
    assert blend.findtext("Amount") == "0.375"
    assert blend.findtext("Instance") == str(0x1234)
    assert blend.findtext("Type") == str(FACE_TYPE)


def test_unset_parts_are_reset_to_zero():
    # The game leaves parts a preset doesn't list as they were, and skips parts listed at exactly
    # 0, so every other part goes in at the tiny reset amount.
    result = _result(("NoseScaleDown", -0.375, 0x1234))
    reset = [
        ("NoseScaleDown", ResourceKey(FACE_TYPE, 0, 0x1234)),  # set by the result: kept once
        ("NoseScaleUp", ResourceKey(FACE_TYPE, 0, 0x5678)),
    ]
    assert preset_blends(result, reset) == [
        ("NoseScaleDown", 0.375, ResourceKey(FACE_TYPE, 0, 0x1234)),
        ("NoseScaleUp", RESET_AMOUNT, ResourceKey(FACE_TYPE, 0, 0x5678)),
    ]
    blends = preset_xml(result, "p", reset).getroot().findall("FaceBlend")
    assert [b.findtext("Amount") for b in blends] == ["0.375", "1e-06"]


def test_zero_amounts_become_the_reset_amount():
    assert reset_amount(0.0) == RESET_AMOUNT
    assert reset_amount(0.5) == 0.5


def test_face_parts_add_the_parts_the_basis_leaves_out():
    eyes_round = ResourceKey(FACE_TYPE, 0, EXTRA_PARTS["EyesRound"])
    basis = SimpleNamespace(
        names=["NoseScaleUp", "EyesRound"], keys=[ResourceKey(FACE_TYPE, 0, 0x5678), eyes_round]
    )
    parts = face_parts(basis)
    assert parts[:2] == [("NoseScaleUp", basis.keys[0]), ("EyesRound", eyes_round)]
    assert len(parts) == 1 + len(EXTRA_PARTS)  # EyesRound not repeated
