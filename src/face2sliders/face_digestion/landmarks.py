"""MediaPipe Face Landmarker: 478 face points, blendshape scores and head pose."""

from __future__ import annotations

from pathlib import Path

import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import vision

FaceLandmarker = vision.FaceLandmarker
FaceLandmarkerResult = vision.FaceLandmarkerResult


def load_landmarker(model_path: Path) -> FaceLandmarker:
    """Creates a landmarker for still images. Close it (or use it in a ``with``) when done."""
    if not model_path.is_file():
        raise FileNotFoundError(f"Face landmarker model not found: {model_path}")
    options = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.IMAGE,
        output_face_blendshapes=True,
        output_facial_transformation_matrixes=True,
        # Two, so a second face in the photo is reported instead of silently ignored.
        num_faces=2,
    )
    return FaceLandmarker.create_from_options(options)


def detect(landmarker: FaceLandmarker, rgb: np.ndarray) -> FaceLandmarkerResult:
    """Runs the landmarker on an RGB uint8 image of shape (height, width, 3)."""
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
    return landmarker.detect(image)
