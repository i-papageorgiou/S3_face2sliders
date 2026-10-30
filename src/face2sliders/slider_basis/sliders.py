"""The base head and every EA facial slider, as per-vertex displacements on that head.

Sliders come in two kinds, and each FACE half uses exactly one:
- morph sliders move vertices directly (BGEO position deltas),
- bone sliders move, scale or rotate face bones (BOND). The change passes down the skeleton
  (scaling the nose bone carries the nose tip with it), and the head's skin weights carry
  the posed bones onto the vertices.

Only the base game's EA packages are read. Custom slider mods are not supported yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from face2sliders.config import Config
from face2sliders.slider_basis.dbpf import PackageSet, ResourceKey
from face2sliders.slider_basis.formats import (
    BOND_TYPE,
    FBLN_TYPE,
    GEOM_TYPE,
    RIG_TYPE,
    SKIN_TYPE,
    BoneDelta,
    Rig,
    fnv32,
    fnv64,
    parse_bgeo,
    parse_bond,
    parse_face,
    parse_fbln,
    parse_geom,
    parse_rig,
    parse_skin,
    parse_vpxy_keys,
)

# EA packages, relative to the game install folder. DeltaBuild0 patches FullBuild0.
EA_PACKAGES = [
    "GameData/Shared/Packages/FullBuild0.package",
    "GameData/Shared/Packages/DeltaBuild0.package",
]

# age_gender → (CAS age/gender flags, mesh prefix). Young adults and adults share the adult
# meshes and bone poses; only the morph blocks differ.
AGE_GENDER = {
    "young_adult_female": (0x12010, "af"),
    "adult_female": (0x12020, "af"),
    "young_adult_male": (0x11010, "am"),
    "adult_male": (0x11020, "am"),
}

# Head mesh parts that sliders reshape (the ones with morph vertex ids). The other parts
# (_1, _3) carry no vertex ids and are left out.
HEAD_PARTS = ["Face_lod0", "Face_lod0_2"]

# Skeleton shared by teens to elders.
RIG_NAME = "auRig"

MIN_EFFECT = 1e-4  # metres; slider halves that move no vertex this far are dropped


@dataclass
class HeadMesh:
    """The base head for one age/gender, LOD0."""

    age_gender: str
    vertices: np.ndarray  # (N, 3) game units (metres), Y up, face towards +Z
    faces: np.ndarray  # (M, 3) vertex indices
    vertex_ids: np.ndarray  # (N,) morph vertex id
    bone_names: list[str]
    bone_rest: np.ndarray  # (B, 4, 4) bone-to-world rest transforms
    bone_indices: np.ndarray  # (N, 4) into bone_names
    bone_weights: np.ndarray  # (N, 4)
    rig: Rig


@dataclass
class SliderMorph:
    """One slider direction (one FACE resource) as per-vertex displacement at weight 1."""

    key: ResourceKey
    name: str  # FACE part name, e.g. "NoseScaleUp"
    slider: str  # FBLN name, e.g. "NoseScale"
    direction: int  # +1 or -1 on the slider; one-way sliders are +1
    regions: int  # FACE region flags
    kind: str  # "morph" or "bones"
    deltas: np.ndarray  # (N, 3)
    opposite: ResourceKey | None = None  # other direction of a two-way slider


def find_packages(config: Config) -> list[Path]:
    """The EA packages to read, from the configured game folder."""
    paths = [config.game_install_dir / p for p in EA_PACKAGES]
    missing = [p for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(
            f"Sims 3 packages not found: {missing[0]}. Set game_install_dir in "
            "config.local.toml (or F2S_GAME_DIR) to the folder that contains GameData."
        )
    return paths


def _age_gender(age_gender: str) -> tuple[int, str]:
    try:
        return AGE_GENDER[age_gender]
    except KeyError:
        raise ValueError(
            f"Unknown age_gender {age_gender!r}; use one of {list(AGE_GENDER)}"
        ) from None


def load_head(pkgs: PackageSet, age_gender: str) -> HeadMesh:
    """Merges the head mesh parts that sliders reshape, with their skinning."""
    _, prefix = _age_gender(age_gender)
    verts, faces, ids, indices, weights = [], [], [], [], []
    names: list[str] = []
    rest: list[np.ndarray] = []
    for part in HEAD_PARTS:
        geom = parse_geom(pkgs.get(pkgs.find(GEOM_TYPE, prefix + part)))
        if geom.vertex_ids is None:
            continue
        skin_key = next(k for k in geom.references if k.type == SKIN_TYPE)
        skin = parse_skin(pkgs.get(skin_key))
        skin_by_hash = {fnv32(n): i for i, n in enumerate(skin.names)}
        # Map this part's own bone list onto one shared list.
        local_to_shared = []
        for h in geom.bone_hashes:
            name = skin.names[skin_by_hash[h]]
            if name not in names:
                names.append(name)
                rest.append(skin.rest[skin_by_hash[h]])
            local_to_shared.append(names.index(name))
        lookup = np.array(local_to_shared or [0])
        faces.append(geom.triangles + sum(len(v) for v in verts))
        verts.append(geom.positions)
        ids.append(geom.vertex_ids)
        indices.append(lookup[np.clip(geom.bone_indices, 0, len(lookup) - 1)])
        weights.append(geom.bone_weights)

    return HeadMesh(
        age_gender=age_gender,
        vertices=np.concatenate(verts),
        faces=np.concatenate(faces),
        vertex_ids=np.concatenate(ids),
        bone_names=names,
        bone_rest=np.array(rest),
        bone_indices=np.concatenate(indices),
        bone_weights=np.concatenate(weights),
        rig=parse_rig(pkgs.get(ResourceKey(RIG_TYPE, 0, fnv64(RIG_NAME)))),
    )


def _world_transforms(rig: Rig, deltas: dict[int, BoneDelta]) -> list[np.ndarray]:
    """Bone-to-world transforms, with any bone deltas applied to the bones' local transforms."""
    world: list[np.ndarray] = []
    for i, parent in enumerate(rig.parents):  # parents always come before their children
        position, rotation, scale = rig.positions[i], rig.rotations[i], rig.scales[i]
        delta = deltas.get(i)
        if delta is not None:
            position = position + np.array(delta.offset)
            scale = scale * (1.0 + np.array(delta.scale))
            if any(delta.rotation):
                # Stored as a change from no rotation: (x, y, z, w - 1).
                x, y, z, w = delta.rotation
                change = Rotation.from_quat([x, y, z, 1.0 + w])
                rotation = (Rotation.from_quat(rotation) * change).as_quat()
        local = np.eye(4)
        local[:3, :3] = Rotation.from_quat(rotation).as_matrix() * scale
        local[:3, 3] = position
        world.append(local if parent < 0 else world[parent] @ local)
    return world


def bone_displacement(head: HeadMesh, deltas: list[BoneDelta]) -> np.ndarray:
    """Per-vertex displacement from a set of bone deltas at weight 1 (linear blend skinning)."""
    rig = head.rig
    by_hash = {fnv32(n): i for i, n in enumerate(rig.names)}
    posed = _world_transforms(
        rig, {by_hash[d.bone_hash]: d for d in deltas if d.bone_hash in by_hash}
    )
    homogeneous = np.c_[head.vertices, np.ones(len(head.vertices))]
    out = np.zeros_like(head.vertices)
    for b, name in enumerate(head.bone_names):
        weight = (head.bone_weights * (head.bone_indices == b)).sum(axis=1)
        if not weight.any():
            continue
        skin = posed[rig.names.index(name)] @ np.linalg.inv(head.bone_rest[b])
        out += weight[:, None] * (homogeneous @ skin.T - homogeneous)[:, :3]
    return out


def load_sliders(pkgs: PackageSet, head: HeadMesh) -> list[SliderMorph]:
    """Every EA facial slider direction, resolved to displacements on ``head``."""
    flags, prefix = _age_gender(head.age_gender)
    id_to_rows: dict[int, list[int]] = {}
    for row, vid in enumerate(head.vertex_ids):
        id_to_rows.setdefault(int(vid), []).append(row)

    out = []
    for fbln_key in pkgs.keys(FBLN_TYPE):
        halves = [k for k in parse_fbln(pkgs.get(fbln_key)) if k in pkgs]
        slider = pkgs.name(fbln_key) or f"{fbln_key.instance:#018x}"
        for i, face_key in enumerate(halves):
            face = parse_face(pkgs.get(face_key))
            deltas = np.zeros_like(head.vertices)
            kind = "morph"
            if face.bgeo in pkgs:
                for vid, d in parse_bgeo(pkgs.get(face.bgeo), flags).items():
                    deltas[id_to_rows.get(vid, [])] = d
            pose = face.bone_poses.get(flags)
            if pose is not None and pose in pkgs:
                bond = next(k for k in parse_vpxy_keys(pkgs.get(pose)) if k.type == BOND_TYPE)
                if bond in pkgs:
                    deltas += bone_displacement(head, parse_bond(pkgs.get(bond)))
                    kind = "bones"
            if np.abs(deltas).max() < MIN_EFFECT:
                continue  # no effect on this head (body sliders, or no data for this age/gender)
            out.append(
                SliderMorph(
                    key=face_key,
                    name=face.part_name or pkgs.name(face_key) or "",
                    slider=slider,
                    direction=-1 if i == 1 else 1,
                    regions=face.regions,
                    kind=kind,
                    deltas=deltas,
                    opposite=halves[1 - i] if len(halves) == 2 else None,
                )
            )
    return out
