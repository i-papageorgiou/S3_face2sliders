"""Build a Sims head slider basis at MediaPipe landmarks.

The landmarker model contains MediaPipe's canonical face with 468
points in centimetres. Y points up and the face looks toward +Z. A
scaled rigid fit (iterative closest point) lines up the faces before
each point is snapped onto a triangle on the Sims head. The reference
face lacks iris landmarks, so landmark indices 468–477 are invalid.

Alignment scales, rotates and moves the whole reference face. Features
can miss their intended positions where Sim and human proportions
differ, such as around the eyes. Use the exported OBJ to check
individual landmarks.
"""

from __future__ import annotations

import json
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from face2sliders.slider_basis.dbpf import ResourceKey
from face2sliders.slider_basis.sliders import HeadMesh, SliderMorph

N_LANDMARKS = 478
N_CANONICAL = 468
NOSE_TIP = 1  # MediaPipe landmark index
MAX_SNAP_DISTANCE = 0.01  # metres; farther points are marked invalid
GEOMETRY_FILE = "geometry_pipeline_metadata_landmarks.binarypb"


@dataclass
class LandmarkMap:
    """Map landmarks to Sims mesh triangles and corner weights."""

    triangles: np.ndarray  # (478,) index into HeadMesh.faces
    barycentric: np.ndarray  # (478, 3) weights for triangle vertices
    valid: np.ndarray  # (478,) False = no reliable match
    # (478,) distances in metres from aligned landmarks to the head.
    distance: np.ndarray


@dataclass
class SliderBasis:
    """Store the base head and slider effects for the fitting step."""

    age_gender: str
    base: np.ndarray  # (478, 3) base head at the landmarks, metres
    # (S, 478, 3) displacement per slider direction at weight 1.
    deltas: np.ndarray
    valid: np.ndarray  # (478,)
    names: list[str]  # FACE part name per row
    sliders: list[str]  # FBLN slider name per row
    directions: list[int]  # +1 / -1 on the slider
    kinds: list[str]  # "morph" or "bones"
    regions: list[int]  # FACE region flags
    keys: list[ResourceKey]  # FACE resource key per row

    @property
    def flat(self) -> bool:
        """No depth: a game basis measured from front screenshots (``eval.calibrate``)."""
        return not (self.base[:, 2].any() or self.deltas[:, :, 2].any())


# Reading the canonical face
def _varint(data: bytes, pos: int) -> tuple[int, int]:
    value, shift = 0, 0
    while True:
        b = data[pos]
        pos += 1
        value |= (b & 0x7F) << shift
        shift += 7
        if b < 0x80:
            return value, pos


def _fields(data: bytes):
    """Yield each protobuf field's number, wire type and value."""
    pos = 0
    while pos < len(data):
        tag, pos = _varint(data, pos)
        number, wire = tag >> 3, tag & 7
        if wire == 0:
            value, pos = _varint(data, pos)
        elif wire == 1:
            value, pos = data[pos : pos + 8], pos + 8
        elif wire == 2:
            length, pos = _varint(data, pos)
            value, pos = data[pos : pos + length], pos + length
        elif wire == 5:
            value, pos = data[pos : pos + 4], pos + 4
        else:
            raise ValueError(f"Unsupported protobuf wire type {wire}")
        yield number, wire, value


def canonical_face(task_path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Return MediaPipe's canonical face vertices and triangles.

    The vertices have shape (468, 3) and are measured in centimetres.
    """
    with zipfile.ZipFile(task_path) as z:
        data = z.read(GEOMETRY_FILE)
    mesh = next(v for n, _, v in _fields(data) if n == 1)
    floats: list[float] = []
    indices: list[int] = []
    for number, wire, value in _fields(mesh):
        if number == 3:  # vertex buffer: x, y, z, u, v per vertex
            floats.extend(struct.unpack(f"<{len(value) // 4}f", value))
        elif number == 4:  # index buffer
            if wire == 0:
                indices.append(value)
            else:
                pos = 0
                while pos < len(value):
                    i, pos = _varint(value, pos)
                    indices.append(i)
    vertices = np.array(floats).reshape(-1, 5)[:, :3]
    return vertices, np.array(indices).reshape(-1, 3)


# Aligning it to the Sims head
def similarity(src: np.ndarray, dst: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Least-squares scale, rotation and translation taking src onto dst (Umeyama), in 2D or
    3D (points as rows)."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s, d = src - mu_s, dst - mu_d
    u, sigma, vt = np.linalg.svd(d.T @ s / len(src))
    sign = np.diag([1.0] * (src.shape[1] - 1) + [np.sign(np.linalg.det(u @ vt))])
    rotation = u @ sign @ vt
    scale = np.trace(np.diag(sigma) @ sign) / (s**2).sum(1).mean()
    return scale, rotation, mu_d - scale * rotation @ mu_s


def closest_on_triangles(
    points: np.ndarray,
    vertices: np.ndarray,
    faces: np.ndarray,
    candidates: int = 24,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return each point's triangle, corner weights and distance."""
    centroids = vertices[faces].mean(1)
    _, near = cKDTree(centroids).query(points, k=min(candidates, len(faces)))
    best_tri = np.zeros(len(points), int)
    best_bary = np.zeros((len(points), 3))
    best_dist = np.full(len(points), np.inf)
    for i, p in enumerate(points):
        for t in np.atleast_1d(near[i]):
            bary = _closest_barycentric(p, *vertices[faces[t]])
            dist = np.linalg.norm(bary @ vertices[faces[t]] - p)
            if dist < best_dist[i]:
                best_tri[i], best_bary[i], best_dist[i] = t, bary, dist
    return best_tri, best_bary, best_dist


def _closest_barycentric(
    p: np.ndarray,
    a: np.ndarray,
    b: np.ndarray,
    c: np.ndarray,
) -> np.ndarray:
    """Find barycentric weights for the closest point on triangle abc.

    Use the method in Ericson, Real-Time Collision Detection 5.1.5.
    """
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = ab @ ap, ac @ ap
    if d1 <= 0 and d2 <= 0:
        return np.array([1.0, 0, 0])
    bp = p - b
    d3, d4 = ab @ bp, ac @ bp
    if d3 >= 0 and d4 <= d3:
        return np.array([0, 1.0, 0])
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        v = d1 / (d1 - d3)
        return np.array([1 - v, v, 0])
    cp = p - c
    d5, d6 = ab @ cp, ac @ cp
    if d6 >= 0 and d5 <= d6:
        return np.array([0, 0, 1.0])
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        w = d2 / (d2 - d6)
        return np.array([1 - w, 0, w])
    va = d3 * d6 - d5 * d4
    if va <= 0 and (d4 - d3) >= 0 and (d5 - d6) >= 0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return np.array([0, 1 - w, w])
    denom = 1.0 / (va + vb + vc)
    v, w = vb * denom, vc * denom
    return np.array([1 - v - w, v, w])


def align_canonical(
    head: HeadMesh,
    canonical: np.ndarray,
    iterations: int = 40,
) -> np.ndarray:
    """Align reference points in metres by trimmed similarity ICP."""
    # Both faces use Y up and face +Z. Align the nose tips first.
    nose = head.vertices[head.vertices[:, 2].argmax()]
    points = canonical * 0.01
    points = points + (nose - points[NOSE_TIP])
    tree = cKDTree(head.vertices)
    for _ in range(iterations):
        dist, nearest = tree.query(points)
        keep = dist <= np.quantile(dist, 0.8)  # ignore the worst matches (e.g. eye holes)
        scale, rotation, shift = similarity(points[keep], head.vertices[nearest[keep]])
        points = scale * points @ rotation.T + shift
    return points


def landmark_map(head: HeadMesh, canonical: np.ndarray) -> LandmarkMap:
    """Places each of the 478 MediaPipe landmarks on the Sims head."""
    aligned = align_canonical(head, canonical)
    tri, bary, dist = closest_on_triangles(aligned, head.vertices, head.faces)
    n_iris = N_LANDMARKS - N_CANONICAL
    return LandmarkMap(
        triangles=np.r_[tri, np.zeros(n_iris, int)],
        barycentric=np.r_[bary, np.tile([1.0, 0, 0], (n_iris, 1))],
        valid=np.r_[dist <= MAX_SNAP_DISTANCE, np.zeros(n_iris, bool)],
        distance=np.r_[dist, np.full(n_iris, np.nan)],
    )


def sample_at_landmarks(
    values: np.ndarray,
    head: HeadMesh,
    lmap: LandmarkMap,
) -> np.ndarray:
    """Interpolate per-vertex values onto the landmarks.

    The shape changes from (N, 3) to (478, 3). Invalid rows are zero.
    """
    corners = values[head.faces[lmap.triangles]]  # (478, 3 corners, 3)
    out = np.einsum("lc,lcd->ld", lmap.barycentric, corners)
    out[~lmap.valid] = 0.0
    return out


def slider_basis(
    head: HeadMesh,
    sliders: list[SliderMorph],
    lmap: LandmarkMap,
) -> SliderBasis:
    """Sample the base head and slider movements at the landmarks."""
    return SliderBasis(
        age_gender=head.age_gender,
        base=sample_at_landmarks(head.vertices, head, lmap),
        deltas=np.array(
            [sample_at_landmarks(s.deltas, head, lmap) for s in sliders],
        ).reshape(len(sliders), N_LANDMARKS, 3),
        valid=lmap.valid,
        names=[s.name for s in sliders],
        sliders=[s.slider for s in sliders],
        directions=[s.direction for s in sliders],
        kinds=[s.kind for s in sliders],
        regions=[s.regions for s in sliders],
        keys=[s.key for s in sliders],
    )


# Saving, so this runs once per install, not per photo
def save_basis(basis: SliderBasis, path: Path) -> Path:
    """Save the basis as NPZ with arrays and JSON slider metadata."""
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "age_gender": basis.age_gender,
        "names": basis.names,
        "sliders": basis.sliders,
        "directions": basis.directions,
        "kinds": basis.kinds,
        "regions": basis.regions,
        "keys": [[k.type, k.group, k.instance] for k in basis.keys],
    }
    np.savez_compressed(
        path,
        base=basis.base,
        deltas=basis.deltas,
        valid=basis.valid,
        meta=json.dumps(meta),
    )
    return path


def load_basis(path: Path) -> SliderBasis:
    """Load a saved slider basis from an NPZ file."""
    with np.load(path) as f:
        meta = json.loads(str(f["meta"]))
        return SliderBasis(
            age_gender=meta["age_gender"],
            base=f["base"],
            deltas=f["deltas"],
            valid=f["valid"],
            names=meta["names"],
            sliders=meta["sliders"],
            directions=meta["directions"],
            kinds=meta["kinds"],
            regions=meta["regions"],
            keys=[ResourceKey(*k) for k in meta["keys"]],
        )


def export_obj(
    path: Path,
    head: HeadMesh,
    landmarks: np.ndarray,
    displacement: np.ndarray | None = None,
) -> Path:
    """Save the head mesh with landmark markers for visual inspection.

    The optional displacement (N, 3) is added to the head before
    export, for example to show one slider at weight 1.
    """
    vertices = head.vertices
    if displacement is not None:
        vertices = vertices + displacement
    r = 0.0012  # marker size, metres
    octahedron = np.array(
        [
            [r, 0, 0],
            [-r, 0, 0],
            [0, r, 0],
            [0, -r, 0],
            [0, 0, r],
            [0, 0, -r],
        ],
    )
    octa_faces = np.array(
        [
            [0, 2, 4],
            [2, 1, 4],
            [1, 3, 4],
            [3, 0, 4],
            [2, 0, 5],
            [1, 2, 5],
            [3, 1, 5],
            [0, 3, 5],
        ],
    )
    lines = ["o sims_head"]
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in vertices]
    lines += [f"f {a + 1} {b + 1} {c + 1}" for a, b, c in head.faces]
    lines.append("o landmarks")
    offset = len(vertices)
    for p in landmarks:
        lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in p + octahedron]
        for a, b, c in octa_faces:
            lines.append(
                f"f {a + offset + 1} {b + offset + 1} {c + offset + 1}",
            )
        offset += 6
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path
