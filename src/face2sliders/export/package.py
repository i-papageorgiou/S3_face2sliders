"""A ready face preset: a Sims 3 ``.package`` holding one CBLN (compound blend) resource.

The user copies the file into ``Mods\\Packages``; nothing here writes into the game or Mods
folders. The CBLN layout matches EA's presets in FullBuild0 and Face Preset Editor's output
byte for byte (docs/sims3_slider_formats.md, section 5). The resource ID is FNV64 of the
preset name, as Face Preset Editor's s3pe file names use, so every preset needs its own name.
"""

from __future__ import annotations

import io
import struct
from pathlib import Path

from PIL import Image

from face2sliders.export.fpe_xml import Parts, preset_blends
from face2sliders.slider_basis.dbpf import ResourceKey
from face2sliders.slider_basis.formats import fnv64

CBLN_TYPE = 0x051DF2DD
FACE_TYPE = 0x0358B08A
CBLN_VERSION = 2
FORMAT_FLAGS = 0x12010  # the same in every EA preset and in Face Preset Editor's output

# Preset type = the CAS panel that lists it. HEAD is Face Preset Editor's value, confirmed in game
# (EA's own head presets store 128); the game applies every slider whatever the panel.
HEAD, EYES, NOSE, MOUTH = 640, 1, 2, 4
# Face Preset Editor's XML Region text → preset type, as the CAS Studio page names its presets.
REGION_TYPES = {"Head": HEAD, "Eyes": EYES, "Nose": NOSE, "Mouth": MOUTH}

# Preset thumbnails: square RGBA PNGs keyed by the preset's ID, one per size and per human age and
# gender (group = age and gender flags), as in EA's CasThumbnails.package. A Mods package's own
# PNGs replace the thumbnail the game would render (docs/sims3_slider_formats.md, section 5).
THUMB_TYPES = {32: 0x626F60CC, 128: 0x626F60CD, 256: 0x626F60CE}
THUMB_GROUPS = [
    gender | age for gender in (0x11000, 0x12000) for age in (2, 4, 8, 0x10, 0x20, 0x40)
]
THUMB_SIZE = max(THUMB_TYPES)

HEADER_SIZE = 96
INDEX_VERSION = 3


def cbln_bytes(name: str, preset_type: int, blends: list[tuple[float, ResourceKey]]) -> bytes:
    """One CBLN resource: the preset name, its panel type and (amount, FACE key) per slider."""
    out = bytearray(struct.pack("<ii", CBLN_VERSION, len(name)))
    out += name.encode("utf-16-le")
    out += struct.pack("<iiI", preset_type, FORMAT_FLAGS, len(blends))
    for amount, key in blends:
        out += struct.pack("<fQII", amount, key.instance, key.group, key.type)
    return bytes(out)


def package_bytes(resources: dict[ResourceKey, bytes]) -> bytes:
    """A DBPF 2.0 package with the resources stored uncompressed."""
    body = bytearray()
    index = bytearray(struct.pack("<I", 0))  # flags 0: every index field stored per entry
    for key, data in resources.items():
        offset = HEADER_SIZE + len(body)
        body += data
        index += struct.pack(
            "<IIIIIIIHH",
            key.type,
            key.group,
            key.instance >> 32,
            key.instance & 0xFFFFFFFF,
            offset,
            len(data) | 0x80000000,  # the high bit is set in every package s3pe writes
            len(data),
            0x0000,  # not compressed
            0x0001,
        )

    header = bytearray(HEADER_SIZE)
    struct.pack_into("<4sII", header, 0, b"DBPF", 2, 0)
    struct.pack_into("<I", header, 36, len(resources))
    struct.pack_into("<I", header, 44, len(index))
    struct.pack_into("<I", header, 60, INDEX_VERSION)
    struct.pack_into("<I", header, 64, HEADER_SIZE + len(body))
    return bytes(header + body + index)


def preset_key(name: str) -> ResourceKey:
    return ResourceKey(CBLN_TYPE, 0, fnv64(name))


def thumbnail_pngs(png: bytes) -> dict[int, bytes]:
    """Every thumbnail size (px → RGBA PNG bytes) from one 256 px square PNG.

    Raises ``ValueError`` for anything else. Re-encoding keeps only the pixels.
    """
    try:
        with Image.open(io.BytesIO(png)) as im:
            if im.format != "PNG" or im.size != (THUMB_SIZE, THUMB_SIZE):
                raise ValueError("thumbnail must be a 256 px square PNG")
            im = im.convert("RGBA")
    except OSError as e:  # PIL.UnidentifiedImageError and truncated files
        raise ValueError("thumbnail is not an image") from e
    out = {}
    for size in THUMB_TYPES:
        buf = io.BytesIO()
        im.resize((size, size), Image.Resampling.LANCZOS).save(buf, "PNG")
        out[size] = buf.getvalue()
    return out


def preset_package_bytes(
    name: str,
    preset_type: int,
    blends: list[tuple[float, ResourceKey]],
    thumbnails: dict[int, bytes] | None = None,
) -> bytes:
    """A ready ``.package`` holding one preset and, optionally, its thumbnails.

    ``thumbnails`` maps size → PNG bytes, as ``thumbnail_pngs`` returns them.
    """
    key = preset_key(name)
    resources = {key: cbln_bytes(name, preset_type, blends)}
    for group in THUMB_GROUPS:
        for size, png in (thumbnails or {}).items():
            resources[ResourceKey(THUMB_TYPES[size], group, key.instance)] = png
    return package_bytes(resources)


def write_preset_package(result: dict, name: str, path: Path, reset: Parts) -> Path:
    """One Head preset holding every slider of a ``result_dict``, as a ready ``.package``.

    ``reset`` (``fpe_xml.face_parts``) lists the face parts to set to 0 where the result doesn't
    set them, so the preset doesn't depend on the face it is applied to.
    """
    blends = [(amount, key) for _, amount, key in preset_blends(result, reset)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(preset_package_bytes(name, HEAD, blends))
    return path
