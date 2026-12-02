"""Parsers for the Sims 3 resources behind a facial slider.

Layouts follow docs/sims3_slider_formats.md, with corrections from the
game files. See notes/goal1_extraction.md for the verification details.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

import numpy as np

from face2sliders.slider_basis.dbpf import ResourceKey

FACE_TYPE = 0x0358B08A  # one slider direction
BGEO_TYPE = 0x067CAA11  # per-vertex morph deltas
BOND_TYPE = 0x0355E0A6  # per-bone deltas
FBLN_TYPE = 0xB52F5055  # one slider: its one or two FACE halves
GEOM_TYPE = 0x015A1849  # mesh
VPXY_TYPE = 0x736884F1  # proxy from a FACE bone pose to a BOND
SKIN_TYPE = 0x00AE6C67  # "BONE"/skcon: names and inverse rest transforms
RIG_TYPE = 0x8EAF13DE  # DeltaBuild0 holds the readable skeletons

# FACE facial region flags (docs section 2).
REGION_FLAGS = {
    "Eyes": 0x001,
    "Nose": 0x002,
    "Mouth": 0x004,
    "TranslateMouth": 0x008,
    "Ears": 0x010,
    "TranslateEyes": 0x020,
    "Face": 0x040,
    "Head": 0x080,
    "Brow": 0x100,
    "Jaw": 0x200,
    "Body": 0x400,
    "Eyelashes": 0x800,
}

# The stored value is round(delta * 2000) with its sign bit flipped.
BGEO_SCALE = 2000.0

# GEOM vertex element usages.
USAGE_POSITION = 1
USAGE_BONE_INDICES = 4
USAGE_BONE_WEIGHTS = 5
USAGE_VERTEX_ID = 10


def _key_table(data: bytes, base: int) -> list[ResourceKey]:
    """Read a resource-key table.

    The field at ``base + 4`` gives the offset relative to ``base + 8``.
    """
    pos = base + 8 + struct.unpack_from("<I", data, base + 4)[0]
    count = struct.unpack_from("<I", data, pos)[0]
    keys = []
    for i in range(count):
        type_, group, instance = struct.unpack_from(
            "<IIQ",
            data,
            pos + 4 + 16 * i,
        )
        keys.append(ResourceKey(type_, group, instance))
    return keys


def _rcol_chunk(data: bytes, index: int = 0) -> int:
    """Offset of an internal chunk inside an RCOL container."""
    _, _, _, external, internal = struct.unpack_from("<5I", data, 0)
    table = 20 + 16 * (internal + external)
    return struct.unpack_from("<I", data, table + 8 * index)[0]


def _string_7bit(data: bytes, pos: int, encoding: str) -> tuple[str, int]:
    """A string with a 7-bit-encoded byte length prefix."""
    length, shift = 0, 0
    while True:
        b = data[pos]
        pos += 1
        length |= (b & 0x7F) << shift
        shift += 7
        if b < 0x80:
            break
    return data[pos : pos + length].decode(encoding), pos + length


# FBLN: one slider
def parse_fbln(data: bytes) -> list[ResourceKey]:
    """Read the slider's FACE halves, positive side first."""
    return [k for k in _key_table(data, 0) if k.type == FACE_TYPE]


# FACE: one slider direction
@dataclass
class FaceRecord:
    """Metadata and resource references for one FACE direction."""

    part_name: str
    bgeo: ResourceKey
    regions: int
    # Each age and gender flag maps to a VPXY key.
    bone_poses: dict[int, ResourceKey] = field(default_factory=dict)


def parse_face(data: bytes) -> FaceRecord:
    """Read a FACE record with one entry per age and gender.

    Each entry has a region followed by (flags, amount, key index)
    items for the mesh and bone pose.
    """
    version = struct.unpack_from("<I", data, 0)[0]
    if version != 8:
        raise ValueError(f"Unsupported FACE version {version}")
    name, pos = _string_7bit(data, 12, "utf-16-be")
    pos += 4  # constant 2
    bgeo = ResourceKey(*struct.unpack_from("<IIQ", data, pos))
    pos += 16
    keys = _key_table(data, 0)
    regions, poses = 0, {}
    n_entries = struct.unpack_from("<I", data, pos)[0]
    pos += 4
    for _ in range(n_entries):
        region, geom_count = struct.unpack_from("<II", data, pos)
        regions |= region
        pos += 8 + 12 * geom_count
        bone_count = struct.unpack_from("<I", data, pos)[0]
        for i in range(bone_count):
            flags, _amount, index = struct.unpack_from(
                "<IfI",
                data,
                pos + 4 + 12 * i,
            )
            if keys[index].type == VPXY_TYPE:
                poses[flags] = keys[index]
        pos += 4 + 12 * bone_count
    return FaceRecord(name, bgeo, regions, poses)


def parse_vpxy_keys(data: bytes) -> list[ResourceKey]:
    """Keys referenced by a VPXY proxy (for a bone pose: its BOND)."""
    return _key_table(data, _rcol_chunk(data) + 4)  # after the "VPXY" tag


# BOND: bone deltas
@dataclass(frozen=True)
class BoneDelta:
    """Changes to a bone's translation, scale, and rotation."""

    bone_hash: int  # FNV-32 of the lower-case bone name
    offset: tuple[float, float, float]
    scale: tuple[float, float, float]  # change in scale: 0 = unchanged
    # Quaternion components are x, y, z, w. All zeros mean no change.
    rotation: tuple[float, float, float, float]


def parse_bond(data: bytes) -> list[BoneDelta]:
    """Read bone transform deltas from a BOND chunk."""
    pos = _rcol_chunk(data)
    _, count = struct.unpack_from("<II", data, pos)
    deltas = []
    for i in range(count):
        h, *v = struct.unpack_from("<I10f", data, pos + 8 + 44 * i)
        deltas.append(
            BoneDelta(
                h,
                tuple(v[0:3]),
                tuple(v[3:6]),
                tuple(v[6:10]),
            )
        )
    return deltas


def fnv32(text: str) -> int:
    """Hash a lowercased string with 32-bit FNV-1."""
    h = 0x811C9DC5
    for c in text.lower().encode():
        h = (h * 0x01000193) & 0xFFFFFFFF ^ c
    return h


def fnv64(text: str) -> int:
    """Hash a string with 64-bit FNV-1, preserving its case."""
    h = 0xCBF29CE484222325
    for c in text.lower().encode():
        h = (h * 0x00000100000001B3) & 0xFFFFFFFFFFFFFFFF ^ c
    return h


# RIG: skeleton in the newer EA format.
@dataclass
class Rig:
    """Skeleton hierarchy and parent-relative bone transforms."""

    names: list[str]
    parents: list[int]  # -1 for the root
    positions: np.ndarray  # (B, 3) relative to the parent
    rotations: np.ndarray  # (B, 4) parent-relative quaternions x, y, z, w
    scales: np.ndarray  # (B, 3)


def parse_rig(data: bytes) -> Rig:
    """Read a skeleton in the newer EA RIG format."""
    major, _minor, count = struct.unpack_from("<IIi", data, 0)
    if major not in (3, 4):
        raise ValueError(
            "Granny rigs are not supported; use the DeltaBuild0 copy",
        )
    pos = 12
    names, parents, positions, rotations, scales = [], [], [], [], []
    for _ in range(count):
        values = struct.unpack_from("<10f", data, pos)
        length = struct.unpack_from("<i", data, pos + 40)[0]
        names.append(data[pos + 44 : pos + 44 + length].decode("ascii"))
        pos += 44 + length
        _opposite, parent, _hash, _flags = struct.unpack_from(
            "<iiII",
            data,
            pos,
        )
        pos += 16
        positions.append(values[0:3])
        rotations.append(values[3:7])
        scales.append(values[7:10])
        parents.append(parent)
    return Rig(
        names,
        parents,
        np.array(positions),
        np.array(rotations),
        np.array(scales),
    )


# BGEO: morph deltas
def parse_bgeo(
    data: bytes,
    age_gender: int,
    lod: int = 0,
) -> dict[int, np.ndarray]:
    """Read position deltas by vertex ID for one age and gender.

    Each delta has three coordinates in game units. Each 16-bit word in
    section 2 represents one vertex. Bit 0 marks a position delta. Bit 1
    marks a normal delta. The upper 14 bits are a signed change to the
    running index into section 3. At each new block, add the previous
    block's delta count, as in CmarNYC's BGEO reader. This parser skips
    normal deltas.
    """
    (
        magic,
        _version,
        n_entries,
        n_lods,
        n_words,
        n_vectors,
    ) = struct.unpack_from("<4s5I", data, 0)
    if magic != b"BGEO":
        raise ValueError("Not a BGEO resource")
    off_entries, off_words, off_vectors = struct.unpack_from("<3I", data, 32)
    words = np.frombuffer(
        data,
        "<i2",
        count=n_words,
        offset=off_words,
    ).astype(int)
    vectors = np.frombuffer(
        data,
        "<u2",
        count=n_vectors * 3,
        offset=off_vectors,
    )
    vectors = (vectors.reshape(-1, 3).astype(float) - 0x8000) / BGEO_SCALE

    out: dict[int, np.ndarray] = {}
    word, running, previous_count = 0, 0, 0
    for e in range(n_entries):
        base = off_entries + 56 * e
        flags = struct.unpack_from("<I", data, base)[0]
        for level in range(n_lods):
            first, n_verts, n_deltas = struct.unpack_from(
                "<III",
                data,
                base + 8 + 12 * level,
            )
            if n_verts == 0:
                continue
            running += previous_count
            wanted = flags == age_gender and level == lod
            for i in range(n_verts):
                w = words[word + i]
                running += w >> 2
                if wanted and w & 1:
                    out[first + i] = vectors[running]
            word += n_verts
            previous_count = n_deltas
    return out


# GEOM: mesh
@dataclass
class Geom:
    """Geometry and skinning data from a GEOM chunk."""

    positions: np.ndarray  # (N, 3)
    triangles: np.ndarray  # (M, 3)
    vertex_ids: np.ndarray | None  # (N,) morph vertex IDs, when present
    bone_hashes: list[int]  # the mesh's own bone list
    bone_indices: np.ndarray | None  # (N, 4) into bone_hashes
    bone_weights: np.ndarray | None  # (N, 4)
    references: list[ResourceKey]  # e.g. its skin controller


def parse_geom(data: bytes) -> Geom:
    """Read vertex, triangle, and skinning data from a GEOM chunk."""
    pos = _rcol_chunk(data)
    chunk = pos
    if data[pos : pos + 4] != b"GEOM":
        raise ValueError("Not a GEOM chunk")
    version, _, _, shader = struct.unpack_from("<4I", data, pos + 4)
    if version != 5:
        raise ValueError(f"Unsupported GEOM version {version}")
    pos += 20
    if shader:
        pos += 4 + struct.unpack_from("<I", data, pos)[0]  # material block
    _merge, _sort, n_verts, n_formats = struct.unpack_from("<4I", data, pos)
    pos += 16
    formats = []
    for _ in range(n_formats):
        usage, dtype = struct.unpack_from("<II", data, pos)
        formats.append((usage, dtype, data[pos + 8]))
        pos += 9
    stride = sum(size for *_, size in formats)
    raw = np.frombuffer(
        data,
        np.uint8,
        count=n_verts * stride,
        offset=pos,
    ).reshape(n_verts, stride)
    pos += n_verts * stride

    columns: dict[int, np.ndarray] = {}
    col = 0
    for usage, _dtype, size in formats:
        chunk_bytes = np.ascontiguousarray(raw[:, col : col + size])
        if usage in (USAGE_POSITION, USAGE_VERTEX_ID) or (
            usage == USAGE_BONE_WEIGHTS and size == 16
        ):
            dt = "<u4" if usage == USAGE_VERTEX_ID else "<f4"
            columns[usage] = chunk_bytes.view(dt).reshape(n_verts, -1)
        elif usage == USAGE_BONE_WEIGHTS:  # 4 bytes, normalised
            columns[usage] = chunk_bytes.astype(float) / 255.0
        elif usage == USAGE_BONE_INDICES:
            columns[usage] = chunk_bytes.astype(int)
        col += size

    pos += 4  # item count (1)
    index_size = data[pos]
    n_points = struct.unpack_from("<I", data, pos + 1)[0]
    pos += 5
    dtype = {1: "<u1", 2: "<u2", 4: "<u4"}[index_size]
    triangles = (
        np.frombuffer(
            data,
            dtype,
            count=n_points,
            offset=pos,
        )
        .reshape(-1, 3)
        .astype(int)
    )
    pos += n_points * index_size
    _skin_index, n_bones = struct.unpack_from("<II", data, pos)
    bone_hashes = list(struct.unpack_from(f"<{n_bones}I", data, pos + 8))

    return Geom(
        positions=columns[USAGE_POSITION][:, :3].astype(float),
        triangles=triangles,
        vertex_ids=columns[USAGE_VERTEX_ID][:, 0].astype(int)
        if USAGE_VERTEX_ID in columns
        else None,
        bone_hashes=bone_hashes,
        bone_indices=columns.get(USAGE_BONE_INDICES),
        bone_weights=columns.get(USAGE_BONE_WEIGHTS),
        references=_key_table(data, chunk + 4),  # after the "GEOM" tag
    )


# Skin controller: bone names and rest transforms
@dataclass
class Skin:
    """Bone names and bone-to-world rest transforms."""

    names: list[str]
    # Bone-to-world rest transforms in column-vector convention.
    rest: np.ndarray  # (B, 4, 4)


def parse_skin(data: bytes) -> Skin:
    """Read bone names and rest transforms from a skin controller."""
    count = struct.unpack_from("<I", data, 4)[0]
    pos, names = 8, []
    for _ in range(count):
        name, pos = _string_7bit(data, pos, "utf-16-be")
        names.append(name)
    n = struct.unpack_from("<I", data, pos)[0]
    # Each inverse rest transform has a 3x3 block and a translation row.
    m = (
        np.frombuffer(
            data,
            "<f4",
            count=n * 12,
            offset=pos + 4,
        )
        .reshape(n, 4, 3)
        .astype(float)
    )
    inverse = np.zeros((n, 4, 4))
    inverse[:, :3, :3] = np.transpose(m[:, :3, :], (0, 2, 1))
    inverse[:, :3, 3] = m[:, 3, :]
    inverse[:, 3, 3] = 1.0
    return Skin(names, np.linalg.inv(inverse))
