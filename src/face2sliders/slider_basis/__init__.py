"""Sims 3 facial data, expressed at the photo's face landmarks.

Read the base head mesh and EA facial sliders from the game's
``.package`` files and sample them at the MediaPipe landmarks. The
result is a slider basis:

    sims_landmarks(weights) = base + Σ weight_i × deltas_i

The planned fitting step compares this basis with the landmarks from
``face_digestion.main.digest``.

Modules, in pipeline order:
- ``dbpf``: package index, RefPack decompression, name map
- ``formats``: parsers for Sims 3 slider, mesh, and rig resources
- ``sliders``: base head and vertex movement for each slider direction
- ``landmark_basis``: landmark mapping, basis files, and OBJ export

Custom slider support would require loading mod packages after
``find_packages`` and locating their FBLN records. See
``notes/goal1_extraction.md`` for format findings.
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
