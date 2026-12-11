"""Build a Sims 3 face preset package with one compound blend (CBLN).

The user installs the output by copying it into ``Mods\\Packages``.
The CBLN layout matches EA's FullBuild0 presets and Face Preset
Editor's output byte for byte. See docs/sims3_slider_formats.md,
section 5. Each preset needs a unique name because the FNV64 hash of
that name gives the resource ID used in Face Preset Editor's s3pe
file names.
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
# All EA presets and Face Preset Editor output use these flags.
FORMAT_FLAGS = 0x12010

# The preset type selects the CAS panel where it appears. HEAD is the
# in-game verified Face Preset Editor value. EA's head presets use 128.
# The game applies every slider regardless of the panel.
HEAD, EYES, NOSE, MOUTH = 640, 1, 2, 4
# Map Face Preset Editor XML regions to CAS Studio preset types.
REGION_TYPES = {"Head": HEAD, "Eyes": EYES, "Nose": NOSE, "Mouth": MOUTH}

# Square thumbnails use the preset ID and an age and gender group,
# with one RGBA PNG per size and human group. This follows EA's
# CasThumbnails.package. The supplied thumbnails replace the rendered
# face. See docs/sims3_slider_formats.md, section 5.
THUMB_TYPES = {32: 0x626F60CC, 128: 0x626F60CD, 256: 0x626F60CE}
_AGE_FLAGS = (2, 4, 8, 0x10, 0x20, 0x40)
_GENDER_FLAGS = (0x11000, 0x12000)
THUMB_GROUPS = [gender | age for gender in _GENDER_FLAGS for age in _AGE_FLAGS]
THUMB_SIZE = max(THUMB_TYPES)

HEADER_SIZE = 96
INDEX_VERSION = 3


def cbln_bytes(
    name: str,
    preset_type: int,
    blends: list[tuple[float, ResourceKey]],
) -> bytes:
    """Encode the name, panel type and slider blends in a CBLN."""
    out = bytearray(struct.pack("<ii", CBLN_VERSION, len(name)))
    out += name.encode("utf-16-le")
    out += struct.pack("<iiI", preset_type, FORMAT_FLAGS, len(blends))
    for amount, key in blends:
        out += struct.pack("<fQII", amount, key.instance, key.group, key.type)
    return bytes(out)


def package_bytes(resources: dict[ResourceKey, bytes]) -> bytes:
    """A DBPF 2.0 package with the resources stored uncompressed."""
    body = bytearray()
    # Zero flags store every index field per entry.
    index = bytearray(struct.pack("<I", 0))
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
            len(data) | 0x80000000,  # s3pe sets the high bit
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
    """Return the preset resource key derived from its name."""
    return ResourceKey(CBLN_TYPE, 0, fnv64(name))


def thumbnail_pngs(png: bytes) -> dict[int, bytes]:
    """Create RGBA PNG thumbnails from a 256 px square PNG.

    Raise ``ValueError`` for invalid input. Re-encode the pixels.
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
    """Build a package with one preset and its optional thumbnails.

    ``thumbnails`` maps sizes to PNG bytes from ``thumbnail_pngs``.
    """
    key = preset_key(name)
    resources = {key: cbln_bytes(name, preset_type, blends)}
    for group in THUMB_GROUPS:
        for size, png in (thumbnails or {}).items():
            thumbnail_key = ResourceKey(THUMB_TYPES[size], group, key.instance)
            resources[thumbnail_key] = png
    return package_bytes(resources)


def write_preset_package(
    result: dict,
    name: str,
    path: Path,
    reset: Parts,
) -> Path:
    """Write one Head preset package with every slider in the result.

    ``reset`` lists parts from ``fpe_xml.face_parts`` to set near zero.
    This produces the same face on every Sim.
    """
    blends = [(amount, key) for _, amount, key in preset_blends(result, reset)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(preset_package_bytes(name, HEAD, blends))
    return path
