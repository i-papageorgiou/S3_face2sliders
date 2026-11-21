"""Putting the photo's landmarks into the Sims head's frame (Goal 5).

The photo and the slider basis use the same 478 MediaPipe landmark numbers, so landmark i in
the photo already matches landmark i on the Sims head. What is left is the frame: the photo's
points are in image units, the head's in metres. Two ways to get a fit target:

- ``align_raw``: move the photo's face onto the Sims base head (scale, rotation, shift) and fit
  that shape directly. The sliders also try to undo the Sim style (big eyes, small chin).
- ``align_raw_2d``: the same in x and y only, for a game basis (no depth); z is set to 0.
- ``align_offset``: measure how the photo differs from MediaPipe's average human face and add
  that difference to the Sims base head, so only the person's differences drive the sliders.
"""

from __future__ import annotations

import numpy as np

from face2sliders.slider_basis.landmark_basis import N_CANONICAL, SliderBasis, similarity


def photo_points(face: dict) -> np.ndarray:
    """The digest's landmarks (478, 3) in the Sims frame: Y up, face towards +Z, pixel units.

    MediaPipe gives x and y as a share of the image width and height, y pointing down, and z in
    about the same scale as x, smaller meaning closer to the camera.
    """
    width, height = face["image_size"]
    points = np.asarray(face["landmarks"], float)
    if points.shape != (478, 3):
        raise ValueError(f"Expected 478 landmarks with x, y, z; got shape {points.shape}")
    return points * [width, -height, -width]


def _apply(points: np.ndarray, scale: float, rotation: np.ndarray, shift: np.ndarray):
    return scale * points @ rotation.T + shift


def align_raw(points: np.ndarray, basis: SliderBasis) -> np.ndarray:
    """The photo's face moved onto the Sims base head (478, 3), metres."""
    valid = basis.valid
    return _apply(points, *similarity(points[valid], basis.base[valid]))


def align_raw_2d(points: np.ndarray, basis: SliderBasis) -> np.ndarray:
    """The photo's face moved onto the base head in x and y (478, 3), z = 0, metres."""
    valid = basis.valid
    scale, rotation, shift = similarity(points[valid, :2], basis.base[valid, :2])
    target = np.zeros_like(points)
    target[:, :2] = _apply(points[:, :2], scale, rotation, shift)
    return target


def align_offset(points: np.ndarray, basis: SliderBasis, canonical: np.ndarray) -> np.ndarray:
    """The Sims base head plus the photo's difference from the canonical face (478, 3), metres.

    ``canonical`` is MediaPipe's canonical face (468, 3) from ``canonical_face``. The iris
    points (468–477) have no canonical match and stay at the base head.
    """
    valid = basis.valid[:N_CANONICAL]
    photo = points[:N_CANONICAL]
    on_canonical = _apply(photo, *similarity(photo[valid], canonical[valid]))
    scale, rotation, _ = similarity(canonical[valid], basis.base[:N_CANONICAL][valid])
    target = basis.base.copy()
    target[:N_CANONICAL] += scale * (on_canonical - canonical) @ rotation.T
    return target
