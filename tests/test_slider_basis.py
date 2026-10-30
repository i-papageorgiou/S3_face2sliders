import struct
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from face2sliders.config import load_config
from face2sliders.slider_basis.dbpf import (
    PackageSet,
    ResourceKey,
    read_package_index,
    refpack_decompress,
)
from face2sliders.slider_basis.formats import (
    FACE_TYPE,
    VPXY_TYPE,
    BoneDelta,
    Rig,
    fnv32,
    parse_bgeo,
    parse_bond,
    parse_face,
    parse_fbln,
    parse_rig,
)
from face2sliders.slider_basis.landmark_basis import (
    _similarity,
    closest_on_triangles,
)
from face2sliders.slider_basis.sliders import HeadMesh, bone_displacement


# RefPack
def refpack(size: int, body: bytes) -> bytes:
    return bytes([0x10, 0xFB]) + size.to_bytes(3, "big") + body


def test_refpack_literals_and_copies() -> None:
    # 4 literals "abcd", then a 2-byte copy (3 bytes, distance 4) → "abcdabc", then end.
    body = bytes([0xE0]) + b"abcd" + bytes([0x00, 0x03]) + bytes([0xFC])
    assert refpack_decompress(refpack(7, body)) == b"abcdabc"


def test_refpack_overlapping_copy() -> None:
    # literal "x", then copy 6 bytes from distance 1: a run of x's (3-byte copy form).
    body = bytes([0x01 | 0x00, 0x00]) + b"x"  # 2-byte form: 1 literal, copy 3 from distance 1
    body += bytes([0x80 | (6 - 4), 0x00, 0x00])  # 3-byte form: copy 6 from distance 1
    body += bytes([0xFC])
    assert refpack_decompress(refpack(10, body)) == b"x" * 10


def test_refpack_size_mismatch_raises() -> None:
    with pytest.raises(ValueError):
        refpack_decompress(refpack(9, bytes([0xE0]) + b"abcd" + bytes([0xFC])))


# DBPF
def write_package(path: Path, resources: dict[ResourceKey, bytes]) -> None:
    """A minimal DBPF 2.0 file with an uncompressed index (no constant fields)."""
    blobs, entries, offset = b"", [], 96
    for key, data in resources.items():
        entries.append((key, offset, len(data)))
        blobs += data
        offset += len(data)
    index = struct.pack("<I", 0)
    for key, off, size in entries:
        index += struct.pack(
            "<8I",
            key.type,
            key.group,
            key.instance >> 32,
            key.instance & 0xFFFFFFFF,
            off,
            size | 0x80000000,
            size,
            0,
        )
    header = bytearray(96)
    header[0:4] = b"DBPF"
    struct.pack_into("<II", header, 4, 2, 0)
    struct.pack_into("<I", header, 36, len(entries))
    struct.pack_into("<I", header, 44, len(index))
    struct.pack_into("<I", header, 64, offset)
    path.write_bytes(bytes(header) + blobs + index)


def test_package_round_trip_and_override(tmp_path: Path) -> None:
    key = ResourceKey(FACE_TYPE, 0, 0x1122334455667788)
    names = struct.pack("<II", 1, 1) + struct.pack("<QI", key.instance, 4) + b"Nose"
    nmap = ResourceKey(0x0166038C, 0, 1)
    write_package(tmp_path / "a.package", {key: b"old", nmap: names})
    write_package(tmp_path / "b.package", {key: b"new"})
    assert key in read_package_index(tmp_path / "a.package")
    pkgs = PackageSet([tmp_path / "a.package", tmp_path / "b.package"])
    assert pkgs.get(key) == b"new"
    assert pkgs.find(FACE_TYPE, "Nose") == key


# Slider records
def key_table(keys: list[ResourceKey]) -> bytes:
    return struct.pack("<I", len(keys)) + b"".join(
        struct.pack("<IIQ", k.type, k.group, k.instance) for k in keys
    )


def test_parse_fbln_lists_face_halves() -> None:
    up, down = ResourceKey(FACE_TYPE, 0, 1), ResourceKey(FACE_TYPE, 0, 2)
    body = b"\x00" * 6
    # The table starts 8 bytes in plus the offset: after the size field and the body.
    data = struct.pack("<III", 3, 4 + len(body), 36) + body + key_table([up, down])
    assert parse_fbln(data) == [up, down]


def test_parse_face_reads_region_and_bone_pose_per_age() -> None:
    name = "NoseScaleUp".encode("utf-16-be")
    pose = ResourceKey(VPXY_TYPE, 1, 99)
    body = bytes([len(name)]) + name + struct.pack("<I", 2) + struct.pack("<IIQ", 0x067CAA11, 0, 5)
    body += struct.pack("<I", 1)  # one entry
    body += struct.pack("<II", 0x002, 1) + struct.pack("<IfI", 0x12010, 1.0, 0)  # region, geom item
    body += struct.pack("<I", 1) + struct.pack("<IfI", 0x12010, 1.0, 1)  # bone item → key 1
    data = struct.pack("<II", 8, 4 + len(body)) + struct.pack("<I", 0) + body
    data += key_table([ResourceKey(0, 0, 0), pose])
    face = parse_face(data)
    assert face.part_name == "NoseScaleUp"
    assert face.regions == 0x002
    assert face.bone_poses == {0x12010: pose}


def test_parse_bgeo_running_index_and_sign() -> None:
    # One entry, LOD0 with 3 vertices and 2 vectors: vertex 0 → vector 0, vertex 2 → vector 1.
    words = [0 << 2 | 1, 0, 1 << 2 | 1]
    vectors = [(0x8000 + 2000, 0x8000, 0x8000 - 1000), (0x8000, 0x8000 + 20, 0x8000)]
    header_size, entry_size = 44, 56
    entry = struct.pack("<II", 0x12010, 0x80) + struct.pack("<III", 0, 3, 2) + b"\x00" * 36
    off_words = header_size + entry_size
    off_vectors = off_words + 2 * len(words)
    data = b"BGEO" + struct.pack(
        "<10I", 0x300, 1, 4, len(words), len(vectors), 8, 12, header_size, off_words, off_vectors
    )
    data += (
        entry
        + struct.pack(f"<{len(words)}h", *words)
        + b"".join(struct.pack("<3H", *v) for v in vectors)
    )
    deltas = parse_bgeo(data, 0x12010)
    assert sorted(deltas) == [0, 2]
    np.testing.assert_allclose(deltas[0], [1.0, 0.0, -0.5])
    np.testing.assert_allclose(deltas[2], [0.0, 0.01, 0.0])
    assert parse_bgeo(data, 0x11010) == {}


def test_parse_bond() -> None:
    chunk = struct.pack("<II", 1, 1) + struct.pack(
        "<I10f", 0xABCD, 0, 1, 2, 0.5, 0.5, 0.5, 0, 0, 0, 0
    )
    rcol = struct.pack("<5I", 3, 1, 0, 0, 1) + b"\x00" * 16 + struct.pack("<II", 44, len(chunk))
    (delta,) = parse_bond(rcol + chunk)
    assert delta.bone_hash == 0xABCD
    assert delta.offset == (0, 1, 2)
    assert delta.scale == (0.5, 0.5, 0.5)


def test_parse_rig_new_format() -> None:
    def bone(name: str, parent: int) -> bytes:
        return (
            struct.pack("<10f", 0, 1, 0, 0, 0, 0, 1, 1, 1, 1)
            + struct.pack("<i", len(name))
            + name.encode()
            + struct.pack("<iiII", -1, parent, fnv32(name), 0)
        )

    data = struct.pack("<IIi", 4, 2, 2) + bone("b__ROOT__", -1) + bone("b__Head__", 0)
    rig = parse_rig(data)
    assert rig.names == ["b__ROOT__", "b__Head__"]
    assert rig.parents == [-1, 0]


def test_fnv32_matches_game_hash() -> None:
    assert fnv32("b__NoseArea__") == 0x27DED11F  # hash used by EA's NoseScale bone pose


# Bone model
def two_bone_head() -> HeadMesh:
    """A parent bone at the origin with a child 1 unit up; one vertex on each, one at 2 up."""
    rig = Rig(
        names=["parent", "child"],
        parents=[-1, 0],
        positions=np.array([[0.0, 0, 0], [0, 1, 0]]),
        rotations=np.array([[0.0, 0, 0, 1], [0, 0, 0, 1]]),
        scales=np.ones((2, 3)),
    )
    rest = np.array([np.eye(4), np.eye(4)])
    rest[1, :3, 3] = [0, 1, 0]
    return HeadMesh(
        age_gender="test",
        vertices=np.array([[0.0, 0.5, 0], [0, 2, 0]]),
        faces=np.zeros((0, 3), int),
        vertex_ids=np.arange(2),
        bone_names=["parent", "child"],
        bone_rest=rest,
        bone_indices=np.array([[0, 0, 0, 0], [1, 0, 0, 0]]),
        bone_weights=np.array([[1.0, 0, 0, 0], [1, 0, 0, 0]]),
        rig=rig,
    )


def test_parent_scale_carries_child() -> None:
    head = two_bone_head()
    out = bone_displacement(head, [BoneDelta(fnv32("parent"), (0, 0, 0), (1, 1, 1), (0, 0, 0, 0))])
    # Parent doubled: its vertex at 0.5 moves to 1.0; the child's vertex at 2.0 moves to 4.0.
    np.testing.assert_allclose(out, [[0, 0.5, 0], [0, 2, 0]], atol=1e-12)


def test_offset_moves_only_that_bone() -> None:
    head = two_bone_head()
    out = bone_displacement(head, [BoneDelta(fnv32("child"), (0.1, 0, 0), (0, 0, 0), (0, 0, 0, 0))])
    np.testing.assert_allclose(out, [[0, 0, 0], [0.1, 0, 0]], atol=1e-12)


# Landmark placement
def test_similarity_recovers_transform() -> None:
    rng = np.random.default_rng(0)
    src = rng.normal(size=(50, 3))
    rot = Rotation.from_euler("xyz", [10, -20, 5], degrees=True).as_matrix()
    dst = 0.01 * src @ rot.T + [1, 2, 3]
    scale, rotation, shift = _similarity(src, dst)
    assert scale == pytest.approx(0.01)
    np.testing.assert_allclose(rotation, rot, atol=1e-9)
    np.testing.assert_allclose(shift, [1, 2, 3], atol=1e-9)


def test_closest_on_triangles() -> None:
    vertices = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0]])
    faces = np.array([[0, 1, 2]])
    tri, bary, dist = closest_on_triangles(
        np.array([[0.25, 0.25, 0.5], [2, 0, 0]]), vertices, faces
    )
    np.testing.assert_allclose(bary[0], [0.5, 0.25, 0.25])
    assert dist[0] == pytest.approx(0.5)
    np.testing.assert_allclose(bary[1], [0, 1, 0])  # clamps to the corner


# Against the real game (skipped when the game folder isn't configured)
def game_packages():
    from face2sliders.slider_basis.sliders import find_packages

    try:
        return find_packages(load_config(env={}))
    except FileNotFoundError:
        pytest.skip("Sims 3 game files not found through config.local.toml")


def test_real_ea_slider_basis() -> None:
    from face2sliders import slider_basis as c

    pkgs = c.PackageSet(game_packages())
    head = c.load_head(pkgs, "young_adult_female")
    sliders = c.load_sliders(pkgs, head)
    assert len({s.slider for s in sliders}) >= 60
    assert {s.kind for s in sliders} == {"bones", "morph"}
    by_name = {s.name: s for s in sliders}
    up, down = by_name["NoseScaleUp"].deltas.ravel(), by_name["NoseScaleDown"].deltas.ravel()
    assert up @ down / np.linalg.norm(up) / np.linalg.norm(down) < -0.9  # opposite directions

    canonical, _ = c.canonical_face(load_config(env={}).landmarker_model)
    basis = c.slider_basis(head, sliders, c.landmark_map(head, canonical))
    assert basis.deltas.shape == (len(sliders), 478, 3)
    assert np.isfinite(basis.deltas).all()
    assert basis.valid.sum() >= 450
