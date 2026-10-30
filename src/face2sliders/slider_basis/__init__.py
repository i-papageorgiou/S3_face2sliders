"""Sims 3 facial data, expressed at the photo's face landmarks.

Reads the base head mesh and every EA facial slider out of the game's ``.package`` files, then
samples them at the 478 MediaPipe landmark positions. The result is a slider basis:

    sims_landmarks(weights) = base + Σ weight_i × deltas_i

which the fitting step solves against the landmarks from ``face_digestion.main.digest``.

Modules, in pipeline order:
- ``dbpf``: package index, RefPack decompression, name map
- ``formats``: FBLN, FACE, BGEO, BOND, GEOM, skin controller and RIG parsers
- ``sliders``: base head + each slider direction as per-vertex displacement
- ``landmark_basis``: MediaPipe canonical face → Sims head, slider basis, saving, OBJ export

Only vanilla EA sliders are read. Custom slider mods are not supported yet: they would add
their packages after ``find_packages`` and need their own FBLN records found.
Format findings are recorded in notes/goal1_extraction.md.
"""

from face2sliders.slider_basis.dbpf import PackageSet, ResourceKey
from face2sliders.slider_basis.landmark_basis import (
    LandmarkMap,
    SliderBasis,
    canonical_face,
    export_obj,
    landmark_map,
    load_basis,
    sample_at_landmarks,
    save_basis,
    similarity,
    slider_basis,
)
from face2sliders.slider_basis.sliders import (
    AGE_GENDER,
    HeadMesh,
    SliderMorph,
    find_packages,
    load_head,
    load_sliders,
)

__all__ = [
    "AGE_GENDER",
    "HeadMesh",
    "LandmarkMap",
    "PackageSet",
    "ResourceKey",
    "SliderBasis",
    "SliderMorph",
    "canonical_face",
    "export_obj",
    "find_packages",
    "landmark_map",
    "load_basis",
    "load_head",
    "load_sliders",
    "sample_at_landmarks",
    "save_basis",
    "similarity",
    "slider_basis",
]
