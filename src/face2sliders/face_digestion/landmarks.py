"""Detect 478 face points, blendshape scores and head pose."""

from __future__ import annotations

from pathlib import Path

import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import vision

FaceLandmarker = vision.FaceLandmarker
FaceLandmarkerResult = vision.FaceLandmarkerResult


def load_landmarker(model_path: Path) -> FaceLandmarker:
    """Create a landmarker for still images.

    Close the landmarker when done, or use it in a ``with`` block.
    """
    if not model_path.is_file():
        raise FileNotFoundError(
            f"Face landmarker model not found: {model_path}",
        )
    options = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.IMAGE,
        output_face_blendshapes=True,
        output_facial_transformation_matrixes=True,
        # Report a second face so the validator can reject the photo.
        num_faces=2,
    )
    return FaceLandmarker.create_from_options(options)


def detect(
    landmarker: FaceLandmarker,
    rgb: np.ndarray,
) -> FaceLandmarkerResult:
    """Run the landmarker on a uint8 RGB array of shape (H, W, 3)."""
    image = mp.Image(
        image_format=mp.ImageFormat.SRGB,
        data=np.ascontiguousarray(rgb),
    )
    return landmarker.detect(image)
