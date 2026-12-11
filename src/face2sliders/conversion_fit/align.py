"""Putting the photo's landmarks into the Sims head's frame (Goal 5).

The photo and the slider basis use the same 478 MediaPipe landmark
numbers, so landmark i in the photo already matches landmark i on the
Sims head. What is left is the frame: the photo's points are in image
units, the head's in metres. Two ways to get a fit target:

- ``align_raw``: move the photo's face onto the Sims base head (scale,
  rotation, shift) and fit that shape directly. The sliders also try to
  undo the Sim style (big eyes, small chin).
- ``align_raw_2d``: the same in x and y only, for a game basis (no
  depth); z is set to 0.
- ``align_offset``: measure how the photo differs from MediaPipe's
  average human face and add that difference to the Sims base head, so
  only the person's differences drive the sliders.

A single photo also shows how the camera saw the face.
``camera_directions`` says how the target would move for a head turned a
little up or down, or left or right, for a closer camera, and for a
different 2D line-up. The fit can solve for these beside the sliders, so
that they aren't read as face shape.
"""

from __future__ import annotations

import numpy as np

from face2sliders.slider_basis.landmark_basis import (
    N_CANONICAL,
    SliderBasis,
    similarity,
)

# The camera terms, in the order of ``camera_directions``' rows. Each is
# relative to the camera of the Sim head the target is lined up on (for
# a game basis, the calibration screenshots' camera).
CAMERA_TERMS = (
    "up_deg",  # chin raised, degrees
    "right_deg",  # nose turned towards the picture's right, degrees
    # 1 represents the effect of a camera CAMERA_REFERENCE_CM away.
    "closeness",
    "shift_x_mm",  # 2D line-up: moved right, mm
    "shift_y_mm",  # moved up, mm
    "scale_pct",  # larger, percent
    "spin_deg",  # turned anticlockwise in the picture, degrees
)
CAMERA_REFERENCE_CM = 100.0


def photo_points(face: dict) -> np.ndarray:
    """Return the digest's landmarks in the Sims coordinate frame.

    The (478, 3) output is in pixel units, with Y up and the face
    towards +Z. MediaPipe gives x and y as a share of the image width
    and height, with y pointing down. Its z is in about the same scale
    as x, with smaller values closer to the camera.
    """
    width, height = face["image_size"]
    points = np.asarray(face["landmarks"], float)
    if points.shape != (478, 3):
        raise ValueError(
            f"Expected 478 landmarks with x, y, z; got shape {points.shape}",
        )
    return points * [width, -height, -width]


def _apply(
    points: np.ndarray,
    scale: float,
    rotation: np.ndarray,
    shift: np.ndarray,
):
    return scale * points @ rotation.T + shift


def align_raw(points: np.ndarray, basis: SliderBasis) -> np.ndarray:
    """Align the photo to the Sims base head.

    Return a (478, 3) array in metres.
    """
    valid = basis.valid
    return _apply(points, *similarity(points[valid], basis.base[valid]))


def align_raw_2d(points: np.ndarray, basis: SliderBasis) -> np.ndarray:
    """Align the face in x and y, with z set to zero.

    Return a (478, 3) array in metres.
    """
    valid = basis.valid
    scale, rotation, shift = similarity(
        points[valid, :2],
        basis.base[valid, :2],
    )
    target = np.zeros_like(points)
    target[:, :2] = _apply(points[:, :2], scale, rotation, shift)
    return target


def camera_directions(
    target: np.ndarray,
    basis: SliderBasis,
    canonical: np.ndarray,
) -> np.ndarray:
    """Compute a 2D fit target's movements under camera changes.

    The (K, 478, 3) result is in metres per unit of each camera term.
    A screenshot or photo gives no reliable depth, so each landmark's
    depth comes from the canonical face (468, 3, centimetres), scaled to
    the target's size: the average face's width (15.3 cm) sets what a
    distance means. Turns are linearised, and so is perspective, in 1 /
    distance. Only x and y move; the iris points, which the canonical
    face lacks, stay put.
    """
    mask = basis.valid[:N_CANONICAL]
    xy = target[:N_CANONICAL, :2]
    # Target metres per real centimetre.
    cm, _, _ = similarity(canonical[mask, :2], xy[mask])
    # Positive depth points towards the camera.
    depth = (canonical[:, 2] - canonical[mask, 2].mean()) * cm
    rel = xy - xy[mask].mean(0)
    zero, one, radian = (
        np.zeros(N_CANONICAL),
        np.ones(N_CANONICAL),
        np.pi / 180,
    )
    moves = {
        "up_deg": np.c_[zero, depth * radian],
        "right_deg": np.c_[depth * radian, zero],
        # Nearer points grow more than farther ones as the camera
        # approaches.
        "closeness": rel * (depth / (CAMERA_REFERENCE_CM * cm))[:, None],
        "shift_x_mm": np.c_[one, zero] * 0.001,
        "shift_y_mm": np.c_[zero, one] * 0.001,
        "scale_pct": rel * 0.01,
        "spin_deg": np.c_[-rel[:, 1], rel[:, 0]] * radian,
    }
    out = np.zeros((len(CAMERA_TERMS), len(target), 3))
    for k, term in enumerate(CAMERA_TERMS):
        out[k, :N_CANONICAL, :2] = moves[term]
    out[:, ~basis.valid] = 0.0
    return out


def tilt_points(
    points: np.ndarray,
    canonical: np.ndarray,
    tilt_deg: float,
) -> np.ndarray:
    """Tilt a photo's landmarks about the face's left–right axis.

    Pivot the ``photo_points`` around the face's centre by ``tilt_deg``
    degrees nose-down. Negative angles raise the chin. This brings a
    photo towards the game camera's view. Use it on photos.

    Each landmark's depth comes from the canonical face, as in
    ``camera_directions``. Only x and y of the first 468 points change,
    so the result is for a 2D fit using a game basis.
    """
    if not tilt_deg:
        return points
    xy = points[:N_CANONICAL, :2]
    # Pixels per canonical centimetre, and how far the face leans
    # sideways in the picture.
    scale, spin, _ = similarity(canonical[:, :2], xy)
    centre = xy.mean(0)
    x, y = ((xy - centre) @ spin).T  # in the face's own upright frame
    # Positive depth points towards the camera.
    depth = (canonical[:, 2] - canonical[:, 2].mean()) * scale
    angle = np.radians(tilt_deg)
    y = y * np.cos(angle) - depth * np.sin(angle)
    out = points.copy()
    out[:N_CANONICAL, :2] = np.c_[x, y] @ spin.T + centre
    return out


def align_offset(
    points: np.ndarray,
    basis: SliderBasis,
    canonical: np.ndarray,
) -> np.ndarray:
    """Add the photo's offset from the canonical face to the base head.

    The (478, 3) output is in metres. The ``canonical`` argument
    is MediaPipe's reference face (468, 3) from
    ``canonical_face``. The iris points (468–477) have no canonical
    match and stay at the base head.
    """
    valid = basis.valid[:N_CANONICAL]
    photo = points[:N_CANONICAL]
    on_canonical = _apply(photo, *similarity(photo[valid], canonical[valid]))
    scale, rotation, _ = similarity(
        canonical[valid],
        basis.base[:N_CANONICAL][valid],
    )
    target = basis.base.copy()
    target[:N_CANONICAL] += scale * (on_canonical - canonical) @ rotation.T
    return target
